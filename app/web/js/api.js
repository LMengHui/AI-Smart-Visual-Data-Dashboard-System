(function () {
  const TOKEN_KEY = 'qpzt_token';
  const USER_KEY = 'qpzt_user';

  function token() {
    return window.localStorage.getItem(TOKEN_KEY) || '';
  }

  function setSession(payload) {
    if (payload && payload.token) {
      window.localStorage.setItem(TOKEN_KEY, payload.token);
      window.localStorage.setItem(USER_KEY, JSON.stringify(payload.user || {}));
    }
  }

  function clearSession() {
    window.localStorage.removeItem(TOKEN_KEY);
    window.localStorage.removeItem(USER_KEY);
  }

  function cachedUser() {
    try {
      return JSON.parse(window.localStorage.getItem(USER_KEY) || 'null');
    } catch (err) {
      return null;
    }
  }

  function buildUrl(path, query) {
    let url = '/api' + path;
    if (query) {
      const parts = [];
      Object.keys(query).forEach(function (key) {
        const value = query[key];
        if (value === undefined || value === null || value === '') return;
        parts.push(encodeURIComponent(key) + '=' + encodeURIComponent(value));
      });
      if (parts.length) url += '?' + parts.join('&');
    }
    return url;
  }

  async function request(method, path, options) {
    const opt = options || {};
    const headers = {};
    if (token()) headers['X-Token'] = token();
    let payload;
    if (opt.form) {
      payload = opt.form;
    } else if (opt.body !== undefined) {
      headers['Content-Type'] = 'application/json';
      payload = JSON.stringify(opt.body);
    }
    let response;
    try {
      response = await fetch(buildUrl(path, opt.query), {
        method: method,
        headers: headers,
        body: payload
      });
    } catch (err) {
      throw new Error('无法连接本地服务，请确认程序仍在运行');
    }
    let data = null;
    const text = await response.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch (err) {
        throw new Error('服务返回内容异常');
      }
    }
    if (response.status === 401) {
      clearSession();
      window.dispatchEvent(new CustomEvent('session:expired'));
      throw new Error((data && data.msg) || '登录状态已失效');
    }
    if (!data) throw new Error('服务无响应');
    if (data.code !== 0) {
      const error = new Error(data.msg || '请求失败');
      error.fields = data.fields || [];
      error.code = data.code;
      throw error;
    }
    return data.data;
  }

  function get(path, query) {
    return request('GET', path, { query: query });
  }

  function post(path, body, query) {
    return request('POST', path, { body: body === undefined ? {} : body, query: query });
  }

  function put(path, body) {
    return request('PUT', path, { body: body || {} });
  }

  function del(path) {
    return request('DELETE', path, {});
  }

  function upload(path, formData) {
    return request('POST', path, { form: formData });
  }

  function saveBase64(name, content) {
    const binary = window.atob(content);
    const buffer = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) buffer[i] = binary.charCodeAt(i);
    const blob = new Blob([buffer], { type: 'application/octet-stream' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = name;
    document.body.appendChild(link);
    link.click();
    window.setTimeout(function () {
      URL.revokeObjectURL(link.href);
      link.remove();
    }, 400);
  }

  window.Api = {
    token: token,
    setSession: setSession,
    clearSession: clearSession,
    cachedUser: cachedUser,
    get: get,
    post: post,
    put: put,
    del: del,
    upload: upload,
    saveBase64: saveBase64
  };
})();
