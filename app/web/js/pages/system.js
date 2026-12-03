(function () {
  const Views = window.Views || (window.Views = {});
  const ROLE_NAME = { admin: '系统管理员', designer: '看板设计者', analyst: '数据分析员', viewer: '看板浏览者' };

  function auditTable(rows, holder) {
    const columns = [
      { key: 'created_at', label: '时间', render: function (row) { return UI.esc(UI.time(row.created_at)); } },
      { key: 'account', label: '账号', render: function (row) {
          return UI.esc(row.account || '-') + '<div class="small muted">' + UI.esc(row.user_id ? 'UID ' + row.user_id : '系统') + '</div>';
        } },
      { key: 'action', label: '操作' },
      { key: 'module', label: '模块', render: function (row) { return UI.tag(row.module || '-', 'grey'); } },
      { key: 'target', label: '对象', render: function (row) { return UI.esc(row.target || '-'); } },
      { key: 'detail', label: '说明', render: function (row) {
          return '<span class="small muted">' + UI.esc((row.detail || '').slice(0, 42)) + '</span>';
        } },
      { key: 'ip', label: '来源', render: function (row) { return '<span class="mono small">' + UI.esc(row.ip || '-') + '</span>'; } }
    ];
    holder.innerHTML = UI.table(columns, rows || [], { empty: '没有匹配的操作记录' });
  }

  Views.audit = {
    title: '审计日志',
    sub: '记录登录、导入、发布、告警处置与系统设置等关键操作',
    render: function (container) {
      container.innerHTML =
        '<div class="page-head"><div><h2>审计日志</h2>' +
          '<p>按模块与关键词检索操作轨迹，便于追溯数据口径变更</p></div><div class="grow"></div>' +
          '<div class="btn-row"><button class="btn" id="au-export">导出当前列表</button></div></div>' +
        '<div id="au-stats" class="grid cols-4 mb-12"></div>' +
        '<div class="split">' +
          '<div class="card"><div class="card-head"><h3>操作记录</h3><div class="grow"></div>' +
            '<span class="small muted" id="au-total"></span></div>' +
            '<div class="card-body tight">' +
              '<div class="filter-bar"><div class="search">⌕<input id="au-keyword" placeholder="搜索操作、对象或账号"></div>' +
              '<select class="select" id="au-module"><option value="">全部模块</option></select>' +
              '<div class="grow"></div><span class="small muted" id="au-page"></span></div>' +
              '<div id="au-table"></div>' +
              '<div class="pager"><button class="btn sm" id="au-prev">上一页</button>' +
                '<button class="btn sm" id="au-next">下一页</button></div>' +
            '</div></div>' +
          '<div class="card" style="align-self:start"><div class="card-head"><h3>近 7 日操作量</h3></div>' +
            '<div class="card-body"><div id="au-chart" style="height:200px"></div>' +
            '<div class="small muted mt-8" id="au-accounts"></div></div></div>' +
        '</div>';

      const tableHolder = container.querySelector('#au-table');
      const statsHolder = container.querySelector('#au-stats');
      const moduleSelect = container.querySelector('#au-module');
      const keyword = container.querySelector('#au-keyword');
      let offset = 0;
      let current = [];
      const size = 20;

      const load = function () {
        UI.loading(tableHolder, '正在读取审计日志');
        Api.get('/audit', {
          module: moduleSelect.value,
          keyword: keyword.value.trim(),
          limit: size,
          offset: offset
        }).then(function (data) {
          current = data.rows || [];
          auditTable(current, tableHolder);
          container.querySelector('#au-total').textContent = '共 ' + UI.num(data.total, 0) + ' 条';
          container.querySelector('#au-page').textContent = '第 ' + (Math.floor(offset / size) + 1) + ' 页';
        }).catch(function (err) {
          UI.error(tableHolder, err.message);
        });
      };

      const loadStats = function () {
        Api.get('/audit/stats').then(function (data) {
          const cards = [
            { label: '日志总数', value: data.total || 0, tone: 'brand' },
            { label: '今日操作', value: data.today || 0, tone: 'teal' },
            { label: '涉及账号', value: data.accounts || 0, tone: 'amber' },
            { label: '业务模块', value: (data.modules || []).length, tone: 'violet' }
          ];
          statsHolder.innerHTML = cards.map(function (card) {
            return '<div class="kpi tone-' + card.tone + '"><div class="k-label">' + card.label +
              '</div><div class="k-value">' + UI.num(card.value, 0) + '</div></div>';
          }).join('');
          moduleSelect.innerHTML = '<option value="">全部模块</option>' + (data.modules || []).map(function (item) {
            return '<option value="' + UI.esc(item) + '">' + UI.esc(item) + '</option>';
          }).join('');
          const daily = data.daily || [];
          container.querySelector('#au-accounts').textContent = '统计周期内共有 ' + (data.accounts || 0) + ' 个账号产生操作。';
          if (daily.length) {
            Charts.render(container.querySelector('#au-chart'), {
              option: {
                grid: { left: 36, right: 12, top: 16, bottom: 26 },
                xAxis: { type: 'category', data: daily.map(function (item) { return item.day.slice(5); }), axisLabel: { fontSize: 10 } },
                yAxis: { type: 'value', axisLabel: { fontSize: 10 } },
                tooltip: { trigger: 'axis' },
                series: [{
                  type: 'bar',
                  data: daily.map(function (item) { return item.total; }),
                  barMaxWidth: 22,
                  itemStyle: { borderRadius: [3, 3, 0, 0] }
                }]
              },
              meta: { kind: 'bar' }
            }, { hideTitle: true });
          }
        }).catch(function (err) {
          UI.error(statsHolder, err.message);
        });
      };

      container.querySelector('#au-prev').addEventListener('click', function () {
        offset = Math.max(0, offset - size);
        load();
      });
      container.querySelector('#au-next').addEventListener('click', function () {
        offset += size;
        load();
      });
      keyword.addEventListener('input', UI.debounce(function () {
        offset = 0;
        load();
      }, 300));
      moduleSelect.addEventListener('change', function () {
        offset = 0;
        load();
      });
      container.querySelector('#au-export').addEventListener('click', function () {
        const rows = [['时间', '账号', '操作', '模块', '对象', '说明', '来源']].concat(current.map(function (row) {
          return [row.created_at, row.account, row.action, row.module, row.target, (row.detail || '').replace(/\s+/g, ' '), row.ip];
        }));
        const csv = rows.map(function (line) {
          return line.map(function (cell) {
            return '"' + String(cell === null || cell === undefined ? '' : cell).replace(/"/g, '""') + '"';
          }).join(',');
        }).join('\r\n');
        const blob = new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' });
        const link = document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = '审计日志-' + new Date().toISOString().slice(0, 10) + '.csv';
        document.body.appendChild(link);
        link.click();
        link.remove();
      });
      load();
      loadStats();
    }
  };

  function settingsForm(settings) {
    return '<div class="grid cols-2" style="gap:14px">' +
        UI.field('公司名称', UI.input('company_name', settings.company_name)) +
        UI.field('系统标题', UI.input('system_title', settings.system_title)) +
      '</div>' +
      '<div class="grid cols-2" style="gap:14px">' +
        UI.field('品牌文字', UI.input('logo_text', settings.logo_text)) +
        UI.field('默认主题', UI.select('theme', [
          { value: 'dark', label: '深色大屏' }, { value: 'light', label: '浅色看板' }
        ], settings.theme)) +
      '</div>' +
      '<div class="grid cols-3" style="gap:14px">' +
        UI.field('默认时间范围（天）', UI.input('default_range', settings.default_range, 'type="number" min="1" max="365"')) +
        UI.field('查询缓存（秒）', UI.input('cache_seconds', settings.cache_seconds, 'type="number" min="0" max="3600"')) +
        UI.field('报表目录', UI.input('report_path', settings.report_path, 'readonly')) +
      '</div>' +
      '<label class="row"><input type="checkbox" name="alert_notify" ' + (settings.alert_notify === '1' ? 'checked' : '') +
        '> 告警命中后在本机提示</label>';
  }

  function openUserDialog(roles, user, done) {
    const editing = !!user;
    const dialog = UI.layer(
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('账号', UI.input('account', user ? user.account : '', editing ? 'readonly' : 'placeholder="登录账号"')) +
        UI.field('姓名', UI.input('name', user ? user.name : '')) +
      '</div>' +
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('角色', UI.select('role_code', roles.map(function (item) {
          return { value: item.code, label: item.name };
        }), user ? user.role_code : (roles[1] ? roles[1].code : 'viewer'))) +
        UI.field('部门', UI.input('dept', user ? user.dept : '')) +
      '</div>' +
      (editing ? UI.field('状态', UI.select('status', [{ value: 1, label: '启用' }, { value: 0, label: '停用' }], user.status)) :
        UI.field('初始密码', UI.input('password', 'qpzt123', 'type="text"'), '新建账号默认密码可由管理员登录后修改')) +
      (editing ? '<div class="row"><button class="btn sm" id="user-reset">重置密码为 qpzt123</button></div>' : ''),
      {
        title: editing ? '编辑账号 · ' + user.name : '新建账号',
        footer: [
          { label: '取消', onClick: function (ctx) { ctx.close(); } },
          { label: '保存', kind: 'primary', onClick: function (ctx) {
              const form = UI.readForm(ctx.body);
              const payload = {
                account: form.account,
                name: form.name,
                role_code: form.role_code,
                dept: form.dept,
                status: Number(form.status === undefined ? 1 : form.status)
              };
              if (!payload.account || !payload.name) {
                UI.toast('账号与姓名不能为空', 'err');
                return;
              }
              let request;
              if (editing) request = Api.put('/users/' + user.id, payload);
              else {
                payload.password = form.password || 'qpzt123';
                request = Api.post('/users', payload);
              }
              request.then(function () {
                UI.toast(editing ? '账号已更新' : '账号已创建', 'ok');
                ctx.close();
                done();
              }).catch(App.toastError);
            } }
        ]
      }
    );
    const reset = dialog.body.querySelector('#user-reset');
    if (reset) {
      reset.addEventListener('click', function () {
        Api.post('/users/' + user.id + '/reset', { password: 'qpzt123' }).then(function () {
          UI.toast('密码已重置为 qpzt123', 'ok');
        }).catch(App.toastError);
      });
    }
    return dialog;
  }

  Views.system = {
    title: '系统设置',
    sub: '账号角色、备份恢复与运行日志',
    render: function (container) {
      container.innerHTML =
        '<div class="page-head"><div><h2>系统设置</h2>' +
          '<p>本机部署，所有配置与数据保存在数据目录内</p></div></div>' +
        '<div class="tabs" id="sys-tabs">' +
          '<div class="tab active" data-tab="base">基本设置</div>' +
          '<div class="tab" data-tab="users">账号与角色</div>' +
          '<div class="tab" data-tab="data">数据维护</div>' +
          '<div class="tab" data-tab="logs">运行日志</div>' +
        '</div><div id="sys-pane"></div>';

      const pane = container.querySelector('#sys-pane');
      const roles = [];
      let users = [];

      const paintBase = function () {
        UI.loading(pane, '正在读取系统设置');
        Api.get('/system/settings').then(function (data) {
          pane.innerHTML = '<div class="split"><div class="card"><div class="card-head"><h3>基础参数</h3></div>' +
            '<div class="card-body"><div id="sys-form">' + settingsForm(data) + '</div>' +
            '<div class="btn-row mt-12"><button class="btn primary" id="sys-save">保存设置</button>' +
            '<span class="small muted" id="sys-save-tip"></span></div></div></div>' +
            '<div class="stack"><div class="card"><div class="card-head"><h3>运行环境</h3></div>' +
            '<div class="card-body" id="sys-env"></div></div>' +
            '<div class="card"><div class="card-head"><h3>健康检查</h3></div>' +
            '<div class="card-body" id="sys-health"></div></div></div></div>';
          container.querySelector('#sys-save').addEventListener('click', function () {
            const form = UI.readForm(pane.querySelector('#sys-form'));
            form.alert_notify = form.alert_notify ? '1' : '0';
            Api.put('/system/settings', form).then(function () {
              UI.toast('设置已保存', 'ok');
            }).catch(App.toastError);
          });
          Api.get('/system/info').then(function (info) {
            pane.querySelector('#sys-env').innerHTML =
              '<div class="status-line"><span class="name">系统</span><span class="detail">' +
                UI.esc(info.name) + ' V' + UI.esc(info.version) + '（' + UI.esc(info.code) + '）</span></div>' +
              '<div class="status-line"><span class="name">数据目录</span><span class="detail mono">' + UI.esc(info.data_dir) + '</span></div>' +
              '<div class="status-line"><span class="name">数据库</span><span class="detail mono">' + UI.esc(info.db_path) + '</span></div>' +
              '<div class="status-line"><span class="name">监听地址</span><span class="detail">' + UI.esc(info.host) + ':' + info.port + '</span></div>';
          }).catch(function (err) {
            pane.querySelector('#sys-env').innerHTML = '<div class="small muted">' + UI.esc(err.message) + '</div>';
          });
          Api.get('/system/health').then(function (data) {
            pane.querySelector('#sys-health').innerHTML = (data.checks || []).map(function (item) {
              return '<div class="status-line"><span class="dot ' + (item.ok ? 'ok' : 'bad') + '"></span>' +
                '<span class="name">' + UI.esc(item.name) + '</span>' +
                '<span class="detail">' + UI.esc(item.detail) + '</span></div>';
            }).join('') + '<div class="row mt-8">' + (data.ok ? UI.tag('整体正常', 'teal') : UI.tag('存在异常项', 'rose')) + '</div>';
          }).catch(function (err) {
            pane.querySelector('#sys-health').innerHTML = '<div class="small muted">' + UI.esc(err.message) + '</div>';
          });
        }).catch(function (err) {
          UI.error(pane, err.message);
        });
      };

      const paintUsers = function () {
        UI.loading(pane, '正在读取账号');
        Api.get('/users').then(function (data) {
          users = data.rows || [];
          roles.length = 0;
          (data.roles || []).forEach(function (item) {
            roles.push(item);
          });
          const columns = [
            { key: 'name', label: '姓名', render: function (row) {
                return '<div style="font-weight:500">' + UI.esc(row.name) + '</div>' +
                  '<div class="small muted mono">' + UI.esc(row.account) + '</div>';
              } },
            { key: 'role_name', label: '角色', render: function (row) {
                return UI.tag(row.role_name || ROLE_NAME[row.role_code] || row.role_code, row.role_code === 'admin' ? 'rose' : 'brand');
              } },
            { key: 'dept', label: '部门', render: function (row) { return UI.esc(row.dept || '-'); } },
            { key: 'status', label: '状态', render: function (row) {
                return row.status ? UI.tag('启用', 'teal') : UI.tag('停用', 'grey');
              } },
            { key: 'last_login_at', label: '最近登录', render: function (row) { return UI.esc(UI.time(row.last_login_at)); } },
            { key: 'op', label: '操作', render: function (row) {
                return '<span class="op" data-user="' + row.id + '">编辑</span>';
              } }
          ];
          pane.innerHTML = '<div class="split"><div class="card"><div class="card-head"><h3>账号列表</h3>' +
              '<div class="grow"></div><button class="btn sm primary" id="user-add">新建账号</button></div>' +
              '<div class="card-body tight" id="user-table">' + UI.table(columns, users, { empty: '暂无账号' }) + '</div></div>' +
            '<div class="card" style="align-self:start"><div class="card-head"><h3>角色权限</h3></div>' +
              '<div class="card-body" id="role-list"></div></div></div>';
          pane.querySelectorAll('[data-user]').forEach(function (element) {
            element.addEventListener('click', function () {
              const id = Number(element.getAttribute('data-user'));
              const user = users.find(function (item) { return item.id === id; });
              openUserDialog(roles, user, paintUsers);
            });
          });
          pane.querySelector('#user-add').addEventListener('click', function () {
            openUserDialog(roles, null, paintUsers);
          });
          const roleHolder = pane.querySelector('#role-list');
          roleHolder.innerHTML = roles.map(function (role) {
            return '<div class="status-line"><span class="dot ok"></span><span class="name">' + UI.esc(role.name) +
              '</span><span class="detail">' + UI.esc(role.description || '') + ' · 账号 ' + role.user_count +
              ' · 权限 ' + role.perm_count + '</span><span class="op" data-role="' + role.code + '">配置</span></div>';
          }).join('');
          roleHolder.querySelectorAll('[data-role]').forEach(function (element) {
            element.addEventListener('click', function () {
              openRoleDialog(element.getAttribute('data-role'), roleHolder);
            });
          });
        }).catch(function (err) {
          UI.error(pane, err.message);
        });
      };

      const openRoleDialog = function (roleCode) {
        Api.get('/roles/' + roleCode + '/permissions').then(function (data) {
          const grouped = {};
          (data.all || []).forEach(function (item) {
            grouped[item.module] = grouped[item.module] || [];
            grouped[item.module].push(item);
          });
          const granted = data.codes || [];
          const dialog = UI.layer(
            '<div class="small muted mb-12">勾选该角色可访问的权限点，保存后对应账号下次登录生效。</div>' +
            '<div class="perm-grid">' + Object.keys(grouped).map(function (module) {
              return '<div class="pg-label">' + UI.esc(module) + '</div><div class="pg-items">' +
                grouped[module].map(function (item) {
                  const checked = granted.indexOf(item.code) >= 0 ? ' checked' : '';
                  return '<label><input type="checkbox" value="' + UI.esc(item.code) + '"' + checked + '>' +
                    UI.esc(item.name) + '</label>';
                }).join('') + '</div>';
            }).join('') + '</div>',
            {
              title: '配置角色权限 · ' + (roleCode === 'admin' ? '系统管理员' : (ROLE_NAME[roleCode] || roleCode)),
              size: 'wide',
              footer: [
                { label: '关闭', onClick: function (ctx) { ctx.close(); } },
                { label: '保存', kind: 'primary', onClick: function (ctx) {
                    const codes = [];
                    ctx.body.querySelectorAll('input[type="checkbox"]').forEach(function (box) {
                      if (box.checked) codes.push(box.value);
                    });
                    Api.put('/roles/' + roleCode + '/permissions', { codes: codes }).then(function () {
                      UI.toast('权限已更新', 'ok');
                      ctx.close();
                      paintUsers();
                    }).catch(App.toastError);
                  } }
              ]
            }
          );
          if (roleCode === 'admin') {
            dialog.body.querySelectorAll('input[type="checkbox"]').forEach(function (box) {
              box.disabled = true;
            });
          }
        }).catch(App.toastError);
      };
      const paintData = function () {
        pane.innerHTML = '<div class="split"><div class="stack">' +
            '<div class="card"><div class="card-head"><h3>数据库备份</h3><div class="grow"></div>' +
              '<button class="btn sm primary" id="data-backup">立即备份</button></div>' +
              '<div class="card-body"><div id="data-storage" class="small muted">读取中…</div>' +
              '<div class="mt-12" id="data-backups"></div></div></div>' +
            '<div class="card"><div class="card-head"><h3>配置导出与清理</h3></div>' +
              '<div class="card-body"><div class="btn-row">' +
                '<button class="btn" id="data-export">导出配置 JSON</button>' +
                '<button class="btn" id="data-clean">清理 30 天前报表</button>' +
              '</div><div class="small muted mt-8">导出内容包含数据集、指标、看板、告警规则与系统设置，可用于迁移或留档。</div></div></div>' +
          '</div><div class="card" style="align-self:start"><div class="card-head"><h3>数据目录</h3></div>' +
            '<div class="card-body small muted" style="line-height:2" id="data-path"></div></div></div>';

        Api.get('/system/storage').then(function (data) {
          pane.querySelector('#data-storage').innerHTML =
            '数据库大小 <b>' + UI.esc(data.bytes_text || UI.bytes(data.bytes)) + '</b> · 表 ' + (data.tables || 0) +
            ' 张 · 日志模式 ' + UI.esc(data.journal || '-') + ' · 更新于 ' + UI.esc(UI.time(data.updated_at));
          pane.querySelector('#data-path').innerHTML =
            '数据目录：<span class="mono">' + UI.esc(data.data_dir || '') + '</span><br>' +
            '报表目录：数据目录下 reports，按日期分子目录<br>' +
            '备份目录：数据目录下 backup';
        }).catch(function (err) {
          pane.querySelector('#data-storage').textContent = err.message;
        });

        const loadBackups = function () {
          Api.get('/system/backups').then(function (data) {
            const columns = [
              { key: 'file', label: '备份文件', render: function (row) { return '<span class="mono small">' + UI.esc(row.file) + '</span>'; } },
              { key: 'text', label: '大小', align: 'right' },
              { key: 'created_at', label: '时间' },
              { key: 'op', label: '操作', render: function (row) {
                  return '<span class="op" data-restore="' + UI.esc(row.file) + '">恢复</span>';
                } }
            ];
            pane.querySelector('#data-backups').innerHTML = UI.table(columns, data.rows || [], { empty: '还没有备份文件' });
            pane.querySelectorAll('[data-restore]').forEach(function (element) {
              element.addEventListener('click', function () {
                const file = element.getAttribute('data-restore');
                UI.confirm('用备份「' + file + '」覆盖当前数据库？当前数据会先另存为 .before-restore 文件。', { danger: true }).then(function (ok) {
                  if (!ok) return;
                  Api.post('/system/restore', { file: file }).then(function () {
                    UI.toast('数据库已恢复，正在重新加载', 'ok');
                    window.setTimeout(function () { window.location.reload(); }, 900);
                  }).catch(App.toastError);
                });
              });
            });
          }).catch(function (err) {
            pane.querySelector('#data-backups').innerHTML = '<div class="small muted">' + UI.esc(err.message) + '</div>';
          });
        };
        loadBackups();

        pane.querySelector('#data-backup').addEventListener('click', function () {
          Api.post('/system/backup', {}).then(function (result) {
            UI.toast('备份完成：' + result.file + '（' + result.text + '）', 'ok');
            loadBackups();
          }).catch(App.toastError);
        });
        pane.querySelector('#data-export').addEventListener('click', function () {
          Api.post('/system/export', {}).then(function (result) {
            UI.toast('配置已导出：' + result.file, 'ok');
          }).catch(App.toastError);
        });
        pane.querySelector('#data-clean').addEventListener('click', function () {
          UI.confirm('清理 30 天前的报表文件？该操作只删除历史快照，不影响业务数据。').then(function (ok) {
            if (!ok) return;
            Api.post('/system/clean', { days: 30 }).then(function (result) {
              UI.toast('已清理 ' + result.removed + ' 个历史文件', 'ok');
            }).catch(App.toastError);
          });
        });
      };

      const paintLogs = function () {
        pane.innerHTML = '<div class="card"><div class="card-head"><h3>运行日志</h3><div class="grow"></div>' +
            '<button class="btn sm ghost" id="log-refresh">刷新</button></div>' +
            '<div class="card-body"><div class="log-view" id="log-body">读取中…</div>' +
            '<div class="small muted mt-8">日志文件位于数据目录 logs 子目录，按天滚动。</div></div></div>';
        const load = function () {
          Api.get('/system/logs', { limit: 200 }).then(function (data) {
            const rows = data.rows || [];
            pane.querySelector('#log-body').textContent = rows.length ? rows.join('\n') : '暂无日志';
          }).catch(function (err) {
            pane.querySelector('#log-body').textContent = err.message;
          });
        };
        pane.querySelector('#log-refresh').addEventListener('click', load);
        load();
      };

      container.querySelectorAll('.tab').forEach(function (tab) {
        tab.addEventListener('click', function () {
          container.querySelectorAll('.tab').forEach(function (item) {
            item.classList.remove('active');
          });
          tab.classList.add('active');
          const name = tab.getAttribute('data-tab');
          if (name === 'base') paintBase();
          else if (name === 'users') paintUsers();
          else if (name === 'data') paintData();
          else paintLogs();
        });
      });
      paintBase();
    }
  };
})();
