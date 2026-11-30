/* Supabase Auth + PostgREST. Tokens and private drafts remain in page memory. */
(() => {
  const config = window.SUPABASE_CONFIG || {};
  const url = (config.url || '').replace(/\/$/, '');
  const key = config.publishableKey || '';
  const ready = /^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(url) && !!key;
  let session = null;
  let generation = 0;
  let authBusy = false;
  const drafts = new Map();
  const status = document.querySelector('#auth-status');
  const cloud = document.querySelector('#cloud-status');
  const form = document.querySelector('#auth-form');
  const logout = document.querySelector('#signout');
  const noteError = '操作失败，内容仍保留在当前页面。请检查网络、登录状态及建表步骤后重试。';

  async function request(path, options = {}, authenticated = false) {
    if (!ready) throw new Error('未配置云端');
    if (authenticated) {
      if (!session) throw new Error('请先登录');
      if (Date.now() >= session.expires_at * 1000 - 30000) {
        const previous = session;
        const fresh = await request('/auth/v1/token?grant_type=refresh_token', {
          method: 'POST', body: JSON.stringify({ refresh_token: previous.refresh_token })
        });
        if (session !== previous) throw new Error('账号已切换');
        session = { ...fresh, expires_at: Math.floor(Date.now() / 1000) + fresh.expires_in };
      }
    }
    const response = await fetch(url + path, {
      ...options,
      headers: { apikey: key, 'Content-Type': 'application/json',
        ...(authenticated ? { Authorization: `Bearer ${session.access_token}` } : {}),
        ...options.headers }
    });
    if (!response.ok) throw new Error(`请求失败 (${response.status})`);
    const body = await response.text();
    return body ? JSON.parse(body) : null;
  }

  function resetSession(next) {
    generation++;
    session = next ? { ...next, expires_at: Math.floor(Date.now() / 1000) + next.expires_in } : null;
    drafts.clear();
    form.hidden = !!session;
    logout.hidden = !session;
    status.textContent = session ? `已登录：${session.user.email}。备注仅当前账号可见。` : '已退出。登录后可保存仅自己可见的备注。';
    render();
  }

  window.privateNoteHtml = id => {
    const draft = drafts.get(id);
    const enabled = ready && !!session;
    return `<section class="private-note" data-note="${esc(id)}">
      <b>我的私人备注</b><small>仅本人账号可见 · 最多 10,000 字 · 点击保存后同步</small>
      <button class="btn" data-load-note ${enabled ? '' : 'disabled'}>查看 / 编辑我的备注</button>
      <div data-editor ${draft ? '' : 'hidden'}>
        <textarea aria-label="本题的私人备注" maxlength="10000" ${draft?.loaded ? '' : 'disabled'}>${esc(draft?.value || '')}</textarea>
        <button class="btn" data-save-note ${draft?.loaded && !draft?.saving ? '' : 'disabled'}>保存备注</button>
        <button class="btn" data-delete-note ${draft?.loaded && !draft?.saving ? '' : 'disabled'}>删除备注</button>
        <small role="status" data-note-status>${esc(draft?.message || '')}</small>
      </div>${enabled ? '' : '<small>请先配置云端并登录。</small>'}</section>`;
  };

  document.querySelector('#list').addEventListener('input', event => {
    if (!event.target.matches('.private-note textarea')) return;
    const section = event.target.closest('[data-note]');
    const draft = drafts.get(section.dataset.note);
    if (draft) { draft.value = event.target.value; draft.message = '尚未保存'; section.querySelector('[data-note-status]').textContent = draft.message; }
  });

  document.querySelector('#list').addEventListener('click', async event => {
    const button = event.target.closest('[data-load-note], [data-save-note], [data-delete-note]');
    if (!button || button.disabled || !session) return;
    const section = button.closest('[data-note]');
    const id = section.dataset.note;
    const user = session.user.id;
    const version = generation;
    const editor = section.querySelector('[data-editor]');
    const textarea = section.querySelector('textarea');
    const message = section.querySelector('[data-note-status]');
    const active = () => generation === version && session?.user.id === user;
    editor.hidden = false;
    button.disabled = true;
    try {
      if (button.hasAttribute('data-load-note')) {
        if (drafts.get(id)?.loaded) { message.textContent = drafts.get(id).message; return; }
        message.textContent = '正在读取…';
        const rows = await request(`/rest/v1/question_notes?select=content&user_id=eq.${encodeURIComponent(user)}&question_id=eq.${encodeURIComponent(id)}`, {}, true);
        if (!active()) return;
        const value = rows[0]?.content || '';
        drafts.set(id, { value, loaded: true, message: rows.length ? '已读取你的备注' : '还没有备注，写下你的理解吧' });
        textarea.value = value;
        textarea.disabled = false;
        section.querySelectorAll('[data-save-note], [data-delete-note]').forEach(b => b.disabled = false);
        message.textContent = drafts.get(id).message;
      } else {
        const draft = drafts.get(id);
        if (!draft?.loaded || draft.saving) return;
        const deleting = button.hasAttribute('data-delete-note');
        if (deleting && !window.confirm('删除本题已保存的备注及当前草稿？')) return;
        const value = textarea.value;
        draft.saving = true;
        section.querySelectorAll('[data-save-note], [data-delete-note]').forEach(b => b.disabled = true);
        message.textContent = '正在保存…';
        if (deleting) {
          await request(`/rest/v1/question_notes?user_id=eq.${encodeURIComponent(user)}&question_id=eq.${encodeURIComponent(id)}`, { method: 'DELETE', headers: { Prefer: 'return=minimal' } }, true);
        } else {
          await request('/rest/v1/question_notes?on_conflict=user_id,question_id', {
            method: 'POST', headers: { Prefer: 'resolution=merge-duplicates,return=minimal' },
            body: JSON.stringify({ user_id: user, question_id: id, content: value })
          }, true);
        }
        if (!active()) return;
        if (deleting) { draft.value = ''; textarea.value = ''; }
        draft.message = !deleting && draft.value !== value ? '已保存之前版本；当前修改尚未保存' : deleting ? '已删除' : '已保存，仅你可见';
        message.textContent = draft.message;
      }
    } catch (error) {
      if (active()) { message.textContent = noteError; const draft = drafts.get(id); if (draft) draft.message = noteError; }
    } finally {
      if (active()) {
        button.disabled = false;
        const draft = drafts.get(id);
        if (draft?.loaded) { draft.saving = false; section.querySelectorAll('[data-save-note], [data-delete-note]').forEach(b => b.disabled = false); }
      }
    }
  });

  async function authenticate(signup) {
    if (!ready || authBusy || !form.reportValidity()) return;
    authBusy = true;
    form.querySelectorAll('button').forEach(b => b.disabled = true);
    status.textContent = '正在处理…';
    try {
      const result = await request(signup ? '/auth/v1/signup' : '/auth/v1/token?grant_type=password', {
        method: 'POST', body: JSON.stringify({ email: document.querySelector('#auth-email').value.trim(), password: document.querySelector('#auth-password').value })
      });
      if (result.access_token) resetSession(result);
      else status.textContent = '注册请求已提交。若邮箱需要确认，请检查邮件并确认后回来登录。';
    } catch (error) { status.textContent = '登录或注册失败。请检查邮箱、密码、邮件确认状态或稍后重试。'; }
    finally { document.querySelector('#auth-password').value = ''; authBusy = false; form.querySelectorAll('button').forEach(b => b.disabled = false); }
  }
  form.addEventListener('submit', event => { event.preventDefault(); authenticate(false); });
  document.querySelector('#signup').onclick = () => authenticate(true);
  logout.onclick = async () => {
    // Clear all private UI immediately, even if server logout is unavailable.
    const token = session?.access_token;
    resetSession(null);
    if (token) {
      try { await request('/auth/v1/logout?scope=local', { method: 'POST', headers: { Authorization: `Bearer ${token}` } }); }
      catch (error) { status.textContent = '本页已退出并清空私人备注。服务器注销失败，已签发令牌将按有效期失效。'; }
    }
  };
  window.addEventListener('beforeunload', event => {
    if ([...drafts.values()].some(d => /尚未保存|操作失败/.test(d.message))) { event.preventDefault(); event.returnValue = ''; }
  });

  async function loadQuestions() {
    if (!ready) {
      cloud.textContent = '离线题库可用。云端未配置：请按 SUPABASE-接入说明.md 完成建表和密钥配置。';
      form.querySelectorAll('button').forEach(b => b.disabled = true);
      render();
      return;
    }
    try {
      let offset = 0, rows = [];
      while (true) {
        const batch = await request(`/rest/v1/questions?select=id,payload,reference_answer,answer_sources&order=position.asc,id.asc&limit=500&offset=${offset}`);
        rows.push(...batch);
        if (batch.length < 500) break;
        offset += batch.length;
      }
      if (!rows.length) throw new Error('题库为空');
      const safeSources = sources => Array.isArray(sources) ? sources.filter(s => typeof s === 'string' && /^https:\/\//i.test(s)) : [];
      BANK.splice(0, BANK.length, ...rows.map(row => ({ ...row.payload, id: row.id, reference_answer: row.reference_answer, answer_sources: safeSources(row.answer_sources) })));
      cloud.textContent = `云端题库已连接 · ${BANK.length} 题。公共参考答案由管理员维护；原有答题骨架未经逐题核验。`;
      renderSidebar(); renderHead(); render(); updateStats();
    } catch (error) {
      cloud.textContent = '云端题库加载失败，当前展示内置题库。请核对配置、网络并执行两个 SQL 文件后刷新。';
      render();
    }
  }
  loadQuestions();
})();
