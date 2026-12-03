(function () {
  const ROUTES = [
    { code: 'overview', name: '运营概览', icon: 'overview', perm: 'dashboard.view' },
    { code: 'datasets', name: '数据接入', icon: 'data', perm: 'dataset.view' },
    { code: 'metrics', name: '指标中心', icon: 'metric', perm: 'metric.view' },
    { code: 'dashboards', name: '看板管理', icon: 'dashboard', perm: 'dashboard.view' },
    { code: 'targets', name: '目标管理', icon: 'metric', perm: 'dashboard.view' },
    { code: 'alerts', name: '告警中心', icon: 'alert', perm: 'alert.view' },
    { code: 'reports', name: '报表订阅', icon: 'report', perm: 'report.view' },
    { code: 'audit', name: '审计日志', icon: 'audit', perm: 'audit.view' },
    { code: 'system', name: '系统设置', icon: 'system', perm: 'system.setting' }
  ];

  const state = {
    meta: null,
    user: null,
    perms: [],
    route: '',
    timer: null
  };

  function can(perm) {
    if (!perm) return true;
    return state.perms.indexOf(perm) >= 0;
  }

  function findRoute(code) {
    return ROUTES.find(function (item) {
      return item.code === code;
    });
  }

  function hashParts() {
    const raw = window.location.hash.replace(/^#\/?/, '');
    if (!raw) return { code: 'overview', args: [] };
    const pieces = raw.split('/');
    return { code: pieces[0], args: pieces.slice(1) };
  }

  function toastError(err) {
    UI.toast(err && err.message ? err.message : '操作失败', 'err');
  }

  function renderLogin(message) {
    const root = document.getElementById('app');
    const appName = (state.meta && state.meta.app && state.meta.app.name) || '企政通 AI 智能可视化数据看板系统';
    root.innerHTML =
      '<div class="login-page">' +
        '<div class="login-left">' +
          '<div class="login-brand"><div class="brand-mark">企</div>' +
            '<div class="brand-text"><strong style="font-size:15px">企政通</strong>' +
            '<span style="color:#7f93b3">AI 智能可视化数据看板系统</span></div></div>' +
          '<h1>把经营数据<br>变成一眼看懂的运营大屏</h1>' +
          '<p>拖拽式配置报表，接入媒体投放、商务合作、推广拉新与算力资源四类指标，自动生成折线、饼图、漏斗等图表，支持定时推送、数据下钻与阈值告警，无需开发即可上线。</p>' +
          '<div class="login-points">' +
            '<div class="login-point"><b>配置即看板</b><span>看板结构以配置描述，拖拽、缩放、改口径后即时生效</span></div>' +
            '<div class="login-point"><b>口径可追溯</b><span>原子指标先聚合、派生指标二次计算，指标卡与明细口径一致</span></div>' +
            '<div class="login-point"><b>异常先知道</b><span>阈值、环比、同比、波动率、连续周期五类规则定时巡检</span></div>' +
            '<div class="login-point"><b>数据可下钻</b><span>从渠道到计划再到明细，逐层定位问题发生的具体位置</span></div>' +
          '</div>' +
        '</div>' +
        '<div class="login-right">' +
          '<h2>登录系统</h2>' +
          '<div class="sub">' + UI.esc(appName) + '</div>' +
          '<div class="field"><label>账号</label><input class="input" id="login-account" value="admin" autocomplete="username"></div>' +
          '<div class="field"><label>密码</label><input class="input" id="login-password" type="password" value="admin123" autocomplete="current-password"></div>' +
          '<div class="login-err" id="login-err">' + UI.esc(message || '') + '</div>' +
          '<button class="btn primary block" id="login-submit" style="height:38px">进入系统</button>' +
          '<div class="login-tip">初始管理员：admin / admin123<br>数据与配置均保存在本机，删除数据目录即可重置。</div>' +
        '</div>' +
      '</div>';
    const submit = function () {
      const account = document.getElementById('login-account').value.trim();
      const password = document.getElementById('login-password').value;
      const tip = document.getElementById('login-err');
      if (!account || !password) {
        tip.textContent = '请输入账号与密码';
        return;
      }
      const button = document.getElementById('login-submit');
      button.disabled = true;
      button.textContent = '正在验证…';
      Api.post('/auth/login', { account: account, password: password })
        .then(function (data) {
          Api.setSession(data);
          state.user = data.user;
          state.perms = data.perms || [];
          return loadMeta();
        })
        .then(function () {
          toastWelcome();
          openShell();
        })
        .catch(function (err) {
          tip.textContent = err.message;
          button.disabled = false;
          button.textContent = '进入系统';
        });
    };
    document.getElementById('login-submit').addEventListener('click', submit);
    document.getElementById('login-password').addEventListener('keydown', function (event) {
      if (event.key === 'Enter') submit();
    });
  }

  function toastWelcome() {
    const hour = new Date().getHours();
    const part = hour < 6 ? '凌晨' : hour < 11 ? '早上' : hour < 14 ? '中午' : hour < 18 ? '下午' : '晚上';
    UI.toast(part + '好，' + ((state.user && state.user.name) || '管理员') + '，欢迎回到数据看板', 'ok');
  }

  function loadMeta() {
    return Api.get('/meta').then(function (data) {
      state.meta = data;
      return data;
    });
  }

  function sidebar() {
    const groups = [];
    ROUTES.forEach(function (item) {
      if (!can(item.perm)) return;
      groups.push(
        '<div class="nav-item" data-route="' + item.code + '">' +
          '<span class="nav-icon">' + UI.icon(item.icon) + '</span>' +
          '<span class="label">' + item.name + '</span>' +
        '</div>'
      );
    });
    const appName = (state.meta && state.meta.app && state.meta.app.name) || '企政通数据看板';
    const version = (state.meta && state.meta.app && state.meta.app.version) || '1.0';
    return '<aside class="sidebar">' +
      '<div class="brand"><div class="brand-mark">企</div><div class="brand-text">' +
        '<strong>企政通</strong><span>AI 数据看板</span></div></div>' +
      '<div class="nav-group">工作台</div>' + groups.join('') +
      '<div class="sidebar-foot" title="' + UI.esc(appName) + '">企政通 AI 数据看板<br>版本 V' + UI.esc(version) + ' · 本地部署</div>' +
      '</aside>';
  }

  function bindSearch() {
    const input = document.getElementById('global-search');
    const panel = document.getElementById('search-panel');
    if (!input || !panel) return;
    let timer = null;
    let seq = 0;
    const hide = function () {
      panel.classList.remove('open');
      panel.innerHTML = '';
    };
    const show = function (data) {
      const groups = data.groups || [];
      if (!groups.length) {
        panel.innerHTML = '<div class="search-empty">没有匹配的“' + UI.esc(data.keyword) + '”</div>';
        panel.classList.add('open');
        return;
      }
      panel.innerHTML = groups.map(function (group) {
        const rows = (group.rows || []).map(function (row) {
          return '<div class="search-row" data-route="' + UI.esc(row.route || '') + '">' +
            '<div class="sr-title">' + UI.esc(row.title) + '</div>' +
            '<div class="sr-desc">' + UI.esc(row.code || '') + '　' + UI.esc(row.desc || '') + '</div>' +
            '</div>';
        }).join('');
        return '<div class="search-group"><div class="sg-head">' + UI.esc(group.name) +
          '<span class="tag grey">' + group.count + '</span></div>' + rows + '</div>';
      }).join('');
      panel.classList.add('open');
      panel.querySelectorAll('[data-route]').forEach(function (row) {
        row.addEventListener('click', function () {
          const route = row.getAttribute('data-route');
          hide();
          input.value = '';
          if (route) window.location.hash = route;
        });
      });
    };
    input.addEventListener('input', function () {
      const keyword = input.value.trim();
      window.clearTimeout(timer);
      if (!keyword) {
        hide();
        return;
      }
      timer = window.setTimeout(function () {
        const current = ++seq;
        Api.get('/search', { q: keyword, limit: 4 }).then(function (data) {
          if (current === seq) show(data);
        }).catch(function (err) {
          panel.innerHTML = '<div class="search-empty">' + UI.esc(err.message) + '</div>';
          panel.classList.add('open');
        });
      }, 260);
    });
    input.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') {
        input.value = '';
        hide();
      }
    });
    document.addEventListener('click', function (event) {
      if (!panel.contains(event.target) && event.target !== input) hide();
    });
  }

  function openShell() {
    const root = document.getElementById('app');
    const user = state.user || Api.cachedUser() || {};
    root.innerHTML = '<div class="shell">' + sidebar() +
      '<div class="main">' +
        '<header class="topbar">' +
          '<div><div class="topbar-title" id="page-title">运营概览</div><div class="topbar-sub" id="page-sub"></div></div>' +
          '<div class="topbar-spacer"></div>' +
          '<div class="top-search"><input class="input" id="global-search" placeholder="搜索数据集、指标、看板、告警" autocomplete="off">' +
            '<div class="search-panel" id="search-panel"></div></div>' +
          '<div class="topbar-time" id="clock"></div>' +
          '<div class="user-chip" id="user-chip">' +
            '<div class="avatar">' + UI.esc((user.name || '管').slice(0, 1)) + '</div>' +
            '<div class="user-meta"><strong>' + UI.esc(user.name || '管理员') + '</strong><span>' + UI.esc(roleText(user.role_code)) + '</span></div>' +
          '</div>' +
        '</header>' +
        '<div class="view" id="view"></div>' +
      '</div>' +
    '</div>';
    root.querySelectorAll('.nav-item').forEach(function (item) {
      item.addEventListener('click', function () {
        window.location.hash = '#/' + item.getAttribute('data-route');
      });
    });
    document.getElementById('user-chip').addEventListener('click', openUserMenu);
    bindSearch();
    tickClock();
    window.clearInterval(state.timer);
    state.timer = window.setInterval(tickClock, 20000);
    route();
  }

  function roleText(code) {
    const map = { admin: '系统管理员', designer: '看板设计者', analyst: '数据分析员', viewer: '看板浏览者' };
    return map[code] || code || '';
  }

  function tickClock() {
    const holder = document.getElementById('clock');
    if (!holder) return;
    const now = new Date();
    const pad = function (value) {
      return value < 10 ? '0' + value : String(value);
    };
    holder.textContent = now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate()) +
      ' ' + pad(now.getHours()) + ':' + pad(now.getMinutes());
  }

  function openUserMenu() {
    const user = state.user || {};
    const dialog = UI.layer(
      '<div class="stack">' +
        '<div class="row"><div class="avatar" style="width:38px;height:38px;font-size:14px">' + UI.esc((user.name || '管').slice(0, 1)) + '</div>' +
          '<div><div style="font-weight:600">' + UI.esc(user.name || '') + '</div>' +
          '<div class="small muted">' + UI.esc(user.account || '') + ' · ' + UI.esc(roleText(user.role_code)) + '</div></div></div>' +
        '<div class="small muted">部门：' + UI.esc(user.dept || '未设置') + '　上次登录：' + UI.esc(UI.time(user.last_login_at)) + '</div>' +
        '<div class="small muted">权限点：' + state.perms.length + ' 个</div>' +
      '</div>',
      {
        title: '账号信息',
        size: 'narrow',
        footer: [
          { label: '修改密码', onClick: function (ctx) { ctx.close(); openPasswordDialog(); } },
          { label: '退出登录', kind: 'danger', onClick: function (ctx) {
              ctx.close();
              Api.post('/auth/logout', {}).finally(function () {
                Api.clearSession();
                window.location.hash = '';
                window.location.reload();
              });
            } }
        ]
      }
    );
    return dialog;
  }

  function openPasswordDialog() {
    const dialog = UI.layer(
      UI.field('原密码', UI.input('old_password', '', 'type="password"')) +
      UI.field('新密码', UI.input('new_password', '', 'type="password" placeholder="至少 6 位"')) +
      UI.field('确认新密码', UI.input('retype', '', 'type="password"')),
      {
        title: '修改密码',
        size: 'narrow',
        footer: [
          { label: '取消', onClick: function (ctx) { ctx.close(); } },
          { label: '保存', kind: 'primary', onClick: function (ctx) {
              const form = UI.readForm(ctx.body);
              if (!form.new_password || form.new_password.length < 6) {
                UI.toast('新密码至少 6 位', 'err');
                return;
              }
              if (form.new_password !== form.retype) {
                UI.toast('两次输入的新密码不一致', 'err');
                return;
              }
              Api.post('/auth/password', { old_password: form.old_password, new_password: form.new_password })
                .then(function () {
                  UI.toast('密码已更新，请重新登录', 'ok');
                  ctx.close();
                  Api.clearSession();
                  window.location.reload();
                })
                .catch(toastError);
            } }
        ]
      }
    );
    return dialog;
  }

  function route() {
    const parts = hashParts();
    if (parts.code === 'designer' && parts.args[0]) {
      document.getElementById('app').innerHTML = '<div class="view" id="view" style="padding:14px 16px"></div>';
      Views.designer.render(document.getElementById('view'), { id: parts.args[0] });
      return;
    }
    if (parts.code === 'screen' && parts.args[0]) {
      const root = document.getElementById('app');
      root.innerHTML = '<div class="view" id="view" style="padding:0"></div>';
      Views.screen.render(document.getElementById('view'), { id: parts.args[0], page: Number(parts.args[1] || 0) });
      return;
    }
    if (parts.code === 'share' && parts.args[0]) {
      const root = document.getElementById('app');
      root.innerHTML = '<div class="view" id="view" style="padding:0"></div>';
      Views.screen.render(document.getElementById('view'), { token: parts.args[0], page: Number(parts.args[1] || 0) });
      return;
    }
    let target = findRoute(parts.code);
    if (!target || !can(target.perm)) {
      target = ROUTES.find(function (item) {
        return can(item.perm);
      });
      if (!target) {
        document.getElementById('view').innerHTML = '<div class="empty">当前账号没有可访问的模块</div>';
        return;
      }
      window.location.hash = '#/' + target.code;
      return;
    }
    if (!document.getElementById('view') || !document.getElementById('page-title')) {
      openShell();
      return;
    }
    state.route = target.code;
    document.querySelectorAll('.nav-item').forEach(function (item) {
      item.classList.toggle('active', item.getAttribute('data-route') === target.code);
    });
    const view = document.getElementById('view');
    const page = Views[target.code];
    document.getElementById('page-title').textContent = (page && page.title) || target.name;
    document.getElementById('page-sub').textContent = (page && page.sub) || '';
    Charts.clearAll();
    const layerHost = document.getElementById('layer-host');
    if (layerHost) layerHost.innerHTML = '';
    document.querySelectorAll('.drawer, .drawer-mask').forEach(function (node) {
      node.parentNode.removeChild(node);
    });
    if (!page || typeof page.render !== 'function') {
      view.innerHTML = '<div class="empty">模块正在建设中</div>';
      return;
    }
    view.scrollTop = 0;
    try {
      page.render(view, state);
    } catch (err) {
      UI.error(view, err.message);
    }
  }

  function boot() {
    loadMeta()
      .then(function () {
        if (!Api.token()) {
          renderLogin('');
          return;
        }
        return Api.get('/auth/profile').then(function (data) {
          state.user = data.user;
          state.perms = data.perms || [];
          openShell();
        });
      })
      .catch(function (err) {
        renderLogin(err.message);
      });
  }

  window.addEventListener('hashchange', function () {
    if (Api.token()) route();
  });

  window.addEventListener('session:expired', function () {
    UI.toast('登录状态已失效，请重新登录', 'err');
    window.setTimeout(function () {
      window.location.reload();
    }, 900);
  });

  window.addEventListener('beforeunload', function () {
    Charts.clearAll();
  });

  window.App = {
    state: state,
    can: can,
    route: route,
    toastError: toastError,
    refresh: function () {
      Charts.resizeAll();
    }
  };

  window.addEventListener('DOMContentLoaded', boot);
})();
