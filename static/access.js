'use strict';
/* 合言葉ゲート（オプトイン）。サーバー側でACCESS_CODE環境変数が設定されている
   ときだけ意味を持つ。未設定なら常に何もしない（このスクリプトは無害）。

   仕組み: window.fetch を差し替え、/api/ 宛のリクエストに合言葉ヘッダを自動付与。
   401（合言葉不一致・未設定）を検知したら入力モーダルを出す。
   他のscript（main.js/appt.js/teams.js/links.js）より必ず先に読み込むこと。 */

(function () {
  const STORAGE_KEY = 'access_code';
  const HEADER = 'X-Access-Code';

  const origFetch = window.fetch.bind(window);
  window.fetch = async function (input, init) {
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    const isApi = url.includes('/api/');
    if (isApi) {
      const code = localStorage.getItem(STORAGE_KEY);
      init = Object.assign({}, init);
      init.headers = Object.assign({}, init.headers, code ? { [HEADER]: code } : {});
    }
    const res = await origFetch(input, init);
    if (isApi && res.status === 401) {
      let body = {};
      try { body = await res.clone().json(); } catch {}
      if ((body.error || '').includes('合言葉')) showGate(body.error);
    }
    return res;
  };

  function showGate(message) {
    if (document.getElementById('access-modal')) return;
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay';
    overlay.id = 'access-modal';
    overlay.innerHTML = `
      <div class="modal">
        <h2>🔑 合言葉を入力してください</h2>
        <p class="modal-hint">このアプリを使うには合言葉が必要です。分からなければゼミの担当者に確認してください。</p>
        <div class="key-row">
          <input id="access-code-input" type="password" placeholder="合言葉" autocomplete="off">
        </div>
        <div class="modal-actions">
          <span id="access-status" class="ng">${message && !message.includes('設定') ? '前回の入力が正しくありませんでした' : ''}</span>
          <button class="btn-primary" id="access-submit">送信</button>
        </div>
      </div>`;
    document.body.appendChild(overlay);
    const submit = () => {
      const v = document.getElementById('access-code-input').value.trim();
      if (!v) return;
      localStorage.setItem(STORAGE_KEY, v);
      location.reload();
    };
    document.getElementById('access-submit').addEventListener('click', submit);
    document.getElementById('access-code-input').addEventListener('keydown', e => {
      if (e.key === 'Enter') submit();
    });
  }
})();
