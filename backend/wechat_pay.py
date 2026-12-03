"""微信支付 APIv3 客户端：签名、Native 下单、订单查询、回调验签与解密。

独立模块，不依赖也不修改 OPCPay / billing.py 链路。
"""
import base64
import json
import logging
import os
import secrets
import time
from pathlib import Path

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

logger = logging.getLogger(__name__)

API_BASE = 'https://api.mch.weixin.qq.com'
USER_AGENT = 'AgentInterviewBank/1.0 (WechatPay-V3)'


class WechatPayError(Exception):
    """微信支付接口调用失败。"""

    def __init__(self, message, status=0, code=''):
        super().__init__(message)
        self.status = status
        self.code = code


def load_private_key(path):
    """加载商户 API 私钥 PEM。"""
    if not path:
        raise ValueError('未配置商户私钥路径')
    raw = Path(path).read_bytes()
    key = serialization.load_pem_private_key(raw, password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError('商户私钥不是 RSA 密钥')
    return key


def load_platform_key(path):
    """加载微信支付平台证书公钥 PEM（用于回调验签）。"""
    if not path:
        raise ValueError('未配置微信支付平台证书路径')
    raw = Path(path).read_bytes()
    try:
        return serialization.load_pem_public_key(raw)
    except ValueError:
        certificate = serialization.load_pem_x509_certificate(raw)
        return certificate.public_key()


class WechatPayClient:
    """微信支付 V3 客户端。所有网络请求由外部传入的 httpx.AsyncClient 发出。"""

    def __init__(self, *, mchid, appid, api_v3_key, serial_no, private_key,
                 platform_key, notify_url, base_url=API_BASE):
        self.mchid = mchid
        self.appid = appid
        self.api_v3_key = api_v3_key
        self.serial_no = serial_no
        self.private_key = private_key
        self.platform_key = platform_key
        self.notify_url = notify_url
        self.base_url = base_url.rstrip('/')

    @classmethod
    def from_env(cls, root=None):
        """从环境变量构造客户端；配置不全返回 None（微信支付视为未启用）。

        证书支持两种提供方式（Render 部署推荐用内容方式，避免把私钥打进镜像）：
        1. WECHAT_PRIVATE_KEY_CONTENT / WECHAT_PLATFORM_CERT_CONTENT：直接放 PEM 内容
        2. WECHAT_PRIVATE_KEY_PATH / WECHAT_PLATFORM_CERT_PATH：本地文件路径
        """
        mchid = os.getenv('WECHAT_MCHID', '').strip()
        appid = os.getenv('WECHAT_APPID', '').strip()
        key = os.getenv('WECHAT_API_V3_KEY', '').strip()
        serial = os.getenv('WECHAT_SERIAL_NO', '').strip()
        notify = os.getenv('WECHAT_NOTIFY_URL', '').strip()
        private_content = os.getenv('WECHAT_PRIVATE_KEY_CONTENT', '').strip()
        platform_content = os.getenv('WECHAT_PLATFORM_CERT_CONTENT', '').strip()
        private_path = os.getenv('WECHAT_PRIVATE_KEY_PATH', '').strip()
        platform_path = os.getenv('WECHAT_PLATFORM_CERT_PATH', '').strip()
        if not all((mchid, appid, key, serial, notify,
                    private_content or private_path, platform_content or platform_path)):
            return None
        if len(key) != 32:
            logger.warning('WECHAT_API_V3_KEY 长度不是 32 位，微信支付未启用')
            return None
        try:
            if private_content:
                private_key = serialization.load_pem_private_key(
                    private_content.encode('utf-8'), password=None)
            else:
                private_key = load_private_key(private_path)
            if platform_content:
                try:
                    platform_key = serialization.load_pem_public_key(platform_content.encode('utf-8'))
                except ValueError:
                    platform_key = serialization.load_pem_x509_certificate(
                        platform_content.encode('utf-8')).public_key()
            else:
                platform_key = load_platform_key(platform_path)
            if not isinstance(private_key, rsa.RSAPrivateKey):
                raise ValueError('商户私钥不是 RSA 密钥')
        except (OSError, ValueError, TypeError) as error:
            logger.warning('微信支付证书加载失败：%s', error)
            return None
        return cls(mchid=mchid, appid=appid, api_v3_key=key, serial_no=serial,
                   private_key=private_key, platform_key=platform_key, notify_url=notify)

    def authorization(self, method, path, body):
        """生成 Authorization 头（WECHATPAY2-SHA256-RSA2048）。"""
        timestamp = str(int(time.time()))
        nonce = secrets.token_hex(16)
        message = f'{method}\n{path}\n{timestamp}\n{nonce}\n{body}\n'
        signature = base64.b64encode(
            self.private_key.sign(message.encode('utf-8'), padding.PKCS1v15(), hashes.SHA256())
        ).decode('ascii')
        return ('WECHATPAY2-SHA256-RSA2048 '
                f'mchid="{self.mchid}",nonce_str="{nonce}",signature="{signature}",'
                f'timestamp="{timestamp}",serial_no="{self.serial_no}"')

    def _headers(self, method, path, body):
        return {
            'Authorization': self.authorization(method, path, body),
            'Accept': 'application/json',
            'Content-Type': 'application/json',
            'User-Agent': USER_AGENT,
        }

    async def _request(self, client, method, path, payload=None):
        body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')) if payload is not None else ''
        url = f'{self.base_url}{path}'
        try:
            response = await client.request(
                method, url, content=body.encode('utf-8') if body else None,
                headers=self._headers(method, path, body), timeout=15,
            )
        except httpx.HTTPError as error:
            raise WechatPayError(f'微信支付请求失败：{type(error).__name__}') from error
        if response.status_code not in (200, 204):
            code = ''
            try:
                code = response.json().get('code', '')
            except ValueError:
                pass
            raise WechatPayError(f'微信支付返回 HTTP {response.status_code}（{code}）',
                                 status=response.status_code, code=code)
        if not response.content:
            return {}
        try:
            return response.json()
        except ValueError as error:
            raise WechatPayError('微信支付返回了无法识别的数据') from error

    async def native_order(self, client, *, out_trade_no, description, amount_fen):
        """Native 下单，返回 code_url（二维码内容）。"""
        if not out_trade_no or not isinstance(amount_fen, int) or amount_fen <= 0:
            raise WechatPayError('下单参数不合法')
        payload = {
            'appid': self.appid,
            'mchid': self.mchid,
            'description': description[:127],
            'out_trade_no': out_trade_no,
            'notify_url': self.notify_url,
            'amount': {'total': amount_fen, 'currency': 'CNY'},
        }
        result = await self._request(client, 'POST', '/v3/pay/transactions/native', payload)
        code_url = result.get('code_url')
        if not isinstance(code_url, str) or not code_url.startswith('weixin://'):
            raise WechatPayError('微信支付未返回有效的二维码链接')
        return code_url

    async def query_order(self, client, out_trade_no):
        """按商户订单号查询支付状态。"""
        if not out_trade_no:
            raise WechatPayError('缺少订单号')
        path = f'/v3/pay/transactions/out-trade-no/{out_trade_no}?mchid={self.mchid}'
        return await self._request(client, 'GET', path)

    def verify_notification(self, headers, body):
        """验签并解密回调，返回支付结果明文 dict。失败抛 WechatPayError。"""
        normalized = {str(key).lower(): value for key, value in headers.items()}
        signature_header = normalized.get('wechatpay-signature', '')
        timestamp = normalized.get('wechatpay-timestamp', '')
        nonce = normalized.get('wechatpay-nonce', '')
        serial = normalized.get('wechatpay-serial', '')
        if not all((signature_header, timestamp, nonce, serial)):
            raise WechatPayError('回调缺少签名头')
        if not timestamp.isdigit() or abs(time.time() - int(timestamp)) > 300:
            raise WechatPayError('回调时间戳无效')
        try:
            signature = base64.b64decode(signature_header, validate=True)
            message = f'{timestamp}\n{nonce}\n{body}\n'.encode('utf-8')
            self.platform_key.verify(signature, message, padding.PKCS1v15(), hashes.SHA256())
        except Exception as error:
            raise WechatPayError('回调签名验证失败') from error
        try:
            payload = json.loads(body)
            resource = payload['resource']
            ciphertext = base64.b64decode(resource['ciphertext'], validate=True)
            associated = resource['associated_data'].encode('utf-8')
            nonce_value = resource['nonce'].encode('utf-8')
            plaintext = AESGCM(self.api_v3_key.encode('utf-8')).decrypt(
                nonce_value, ciphertext, associated)
            return json.loads(plaintext.decode('utf-8'))
        except Exception as error:
            raise WechatPayError('回调数据解密失败') from error
