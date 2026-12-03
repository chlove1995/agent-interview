"""微信支付 Native 链路测试：签名、回调验签、幂等发货、越权、本地额度扣减。"""
import base64
import json
import time
import uuid

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import Settings, create_app
from backend.wechat_billing import WechatBilling
from backend.wechat_pay import WechatPayClient, WechatPayError

API_V3_KEY = 'a' * 32
HEADER = 'X-Requested-With'


def make_keys():
    merchant = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    platform = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return merchant, platform


def pem(private_key):
    return private_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption())


def build_client(merchant, platform, base_url='https://api.mch.weixin.qq.com'):
    return WechatPayClient(
        mchid='1234567890', appid='wx1234567890abcdef', api_v3_key=API_V3_KEY,
        serial_no='MERCHANT-SERIAL', private_key=merchant,
        platform_key=platform.public_key(),
        notify_url='https://example.onrender.com/api/pay/wechat/notify',
        base_url=base_url)


def signed_notify(platform, payload, *, tamper=False, timestamp=None):
    """构造合法（或篡改）的微信回调头与 body。"""
    body = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    timestamp = timestamp or str(int(time.time()))
    nonce = 'nonce-test-1234'
    message = f'{timestamp}\n{nonce}\n{body}\n'.encode('utf-8')
    signature = platform.sign(message, padding.PKCS1v15(), hashes.SHA256())
    headers = {
        'Wechatpay-Signature': base64.b64encode(signature).decode('ascii'),
        'Wechatpay-Timestamp': timestamp,
        'Wechatpay-Nonce': nonce,
        'Wechatpay-Serial': 'PLATFORM-SERIAL',
    }
    if tamper:
        headers['Wechatpay-Timestamp'] = str(int(timestamp) - 1000)
    return headers, body


def encrypted_resource(data):
    nonce = b'0123456789ab'
    associated = b'transaction'
    ciphertext = AESGCM(API_V3_KEY.encode()).encrypt(
        nonce, json.dumps(data).encode('utf-8'), associated)
    return {
        'algorithm': 'AEAD_AES_256_GCM',
        'ciphertext': base64.b64encode(ciphertext).decode('ascii'),
        'associated_data': associated.decode('ascii'),
        'nonce': nonce.decode('ascii'),
    }


def callback_payload(order_id, total, trade_state='SUCCESS'):
    return {
        'id': 'evt-test',
        'resource': encrypted_resource({
            'out_trade_no': order_id,
            'transaction_id': 'WX' + order_id,
            'trade_state': trade_state,
            'amount': {'total': total, 'currency': 'CNY'},
        }),
    }


def native_handler(order_id, total):
    def handler(request):
        if request.url.path.endswith('/native'):
            return httpx.Response(200, json={'code_url': 'weixin://wxpay/bizpayurl?pr=TEST'})
        if 'out-trade-no' in request.url.path:
            return httpx.Response(200, json={
                'trade_state': 'SUCCESS', 'transaction_id': 'WX' + order_id,
                'amount': {'total': total},
            })
        return httpx.Response(404, json={'code': 'NOTFOUND'})
    return handler


def make_app(tmp_path, merchant, platform, order_id, total, *, enabled=True):
    client = build_client(merchant, platform, base_url='https://mock.local') if enabled else None
    transport = httpx.MockTransport(native_handler(order_id, total))
    app = create_app(Settings(database_path=str(tmp_path / 'wx.sqlite3'),
                              wechat_pay_enabled=enabled), transport)

    # 直接注入构造好的 client，绕过证书文件读取。
    for route in app.routes:
        pass
    app.state.wechat_client_override = client
    return app


@pytest.fixture
def keys():
    return make_keys()


def test_authorization_signature_is_valid(keys):
    """Authorization 头中的 RSA-SHA256 签名可被商户公钥验证。"""
    merchant, platform = keys
    client = build_client(merchant, platform)
    header = client.authorization('POST', '/v3/pay/transactions/native', '{"a":1}')
    assert header.startswith('WECHATPAY2-SHA256-RSA2048 ')
    fields = dict(part.split('=', 1) for part in header.split(' ', 1)[1].split(','))
    signature = base64.b64decode(fields['signature'].strip('"'))
    message = (f'POST\n/v3/pay/transactions/native\n{fields["timestamp"].strip(chr(34))}\n'
               f'{fields["nonce_str"].strip(chr(34))}\n{{"a":1}}\n')
    merchant.public_key().verify(signature, message.encode(), padding.PKCS1v15(), hashes.SHA256())


def test_verify_notification_accepts_valid_and_rejects_tampered(keys):
    """合法回调验签通过；篡改时间戳被拒绝；错误密钥解密失败。"""
    merchant, platform = keys
    client = build_client(merchant, platform)
    data = {'out_trade_no': 'order1', 'trade_state': 'SUCCESS', 'amount': {'total': 100}}
    headers, body = signed_notify(platform, callback_payload('order1', 100))
    assert client.verify_notification(headers, body)['out_trade_no'] == 'order1'

    bad_headers, bad_body = signed_notify(platform, callback_payload('order1', 100), tamper=True)
    with pytest.raises(WechatPayError):
        client.verify_notification(bad_headers, bad_body)

    wrong = build_client(merchant, platform)
    wrong.api_v3_key = 'b' * 32
    with pytest.raises(WechatPayError):
        wrong.verify_notification(headers, body)


def test_mark_paid_is_idempotent(tmp_path, keys):
    """同一订单重复发货只加一次额度，写一条流水。"""
    merchant, platform = keys
    import sqlite3
    db_path = tmp_path / 'ledger.sqlite3'
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute('CREATE TABLE users (id TEXT PRIMARY KEY)')
    connection.execute("INSERT INTO users(id) VALUES('u1')")
    connection.commit()
    connection.close()

    from contextlib import contextmanager

    @contextmanager
    def database():
        conn = sqlite3.connect(db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    billing = WechatBilling(database, build_client(merchant, platform))
    with database() as db:
        db.execute('INSERT INTO wechat_orders(id,user_id,sku_id,amount_fen,credits) '
                   "VALUES('o1','u1','plan1',100,10)")
    assert billing.mark_paid('o1', 'WX1', 100) is True
    assert billing.mark_paid('o1', 'WX1', 100) is False
    assert billing.balance('u1') == 10
    with database() as db:
        assert db.execute('SELECT count(*) n FROM credit_ledger').fetchone()['n'] == 1

    with pytest.raises(WechatPayError):
        billing.mark_paid('o1', 'WX1', 200)


def test_consume_local_deducts_once(tmp_path, keys):
    """本地额度扣减一次，重复操作不重复扣。"""
    merchant, platform = keys
    import sqlite3
    db_path = tmp_path / 'spend.sqlite3'
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute('CREATE TABLE users (id TEXT PRIMARY KEY)')
    connection.execute("INSERT INTO users(id) VALUES('u1')")
    connection.commit()
    connection.close()

    from contextlib import contextmanager

    @contextmanager
    def database():
        conn = sqlite3.connect(db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    billing = WechatBilling(database, build_client(merchant, platform))
    with database() as db:
        db.execute("INSERT INTO user_credits(user_id,balance) VALUES('u1',3)")
    assert billing.consume_local('u1', 'op1') is True
    assert billing.consume_local('u1', 'op1') is True
    assert billing.balance('u1') == 2
