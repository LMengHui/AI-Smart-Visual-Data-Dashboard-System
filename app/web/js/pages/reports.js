(function () {
  const Views = window.Views || (window.Views = {});
  const PERIODS = [
    { value: 'day', label: '每日' },
    { value: 'week', label: '每周' },
    { value: 'month', label: '每月' }
  ];
  const WEEKDAYS = [
    { value: 1, label: '周一' }, { value: 2, label: '周二' }, { value: 3, label: '周三' },
    { value: 4, label: '周四' }, { value: 5, label: '周五' }, { value: 6, label: '周六' }, { value: 7, label: '周日' }
  ];

  function renderSections(sections) {
    if (!sections || !sections.length) return '<div class="empty">该看板页签还没有可汇总的组件</div>';
    return sections.map(function (section) {
      if (section.error) {
        return '<div class="rp-sec"><h4>' + UI.esc(section.title) + '</h4>' +
          '<div class="small" style="color:#e5484d">取数失败：' + UI.esc(section.error) + '</div></div>';
      }
      const totals = (section.totals || []).map(function (item) {
        return '<div class="row" style="justify-content:space-between;padding:3px 0">' +
          '<span class="small muted">' + UI.esc(item.name) + '</span>' +
          '<b style="font-size:13px">' + UI.esc(item.text) + ' <span class="small muted">' + UI.esc(item.unit || '') + '</span></b></div>';
      }).join('');
      return '<div class="rp-sec"><h4>' + UI.esc(section.title) + '</h4>' + totals +
        (section.table ? '<div class="mt-8" style="overflow:auto;max-height:220px">' + section.table + '</div>' : '') + '</div>';
    }).join('');
  }

  function openPreview(task) {
    const dialog = UI.layer('<div class="report-preview" id="rp-body">正在生成预览…</div>', {
      title: '报表预览 · ' + task.name,
      size: 'wide'
    });
    const holder = dialog.body.querySelector('#rp-body');
    Api.post('/reports/tasks/' + task.id + '/preview', {}).then(function (data) {
      const info = data.task || {};
      holder.innerHTML = '<h3>' + UI.esc(info.name) + '</h3>' +
        '<div class="rp-meta">' + UI.esc(info.period_text || '') + ' · 看板 ' + UI.esc(info.dashboard_name || '') +
        ' · 接收人 ' + UI.esc(info.receivers || '本机') + '</div>' +
        renderSections(data.sections);
    }).catch(function (err) {
      UI.error(holder, err.message);
    });
  }

  function openTaskDialog(tasks, dashboards, task, done) {
    const editing = !!task;
    const body =
      UI.field('任务名称', UI.input('name', task ? task.name : '', 'placeholder="例如：媒体投放日报"')) +
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('关联看板', UI.select('dashboard_id', dashboards.map(function (item) {
          return { value: item.id, label: item.name };
        }), task ? task.dashboard_id : (dashboards[0] ? dashboards[0].id : ''))) +
        UI.field('报表周期', UI.select('period', PERIODS, task ? task.period : 'day')) +
      '</div>' +
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('执行时刻', '<input class="input" name="run_time" type="time" value="' + UI.esc(task ? task.run_time : '09:00') + '">') +
        UI.field('每周执行日', UI.select('weekday', WEEKDAYS, task ? task.weekday : 1)) +
      '</div>' +
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('每月执行日', UI.input('monthday', task ? task.monthday : 1, 'type="number" min="1" max="28"')) +
        UI.field('输出格式', UI.input('formats', task ? task.formats : 'csv,html', 'placeholder="csv,html"')) +
      '</div>' +
      UI.field('接收人', UI.input('receivers', task ? task.receivers : '', 'placeholder="运营组, 部门负责人"')) +
      UI.field('状态', UI.select('status', [{ value: 1, label: '启用' }, { value: 0, label: '停用' }], task ? task.status : 1));
    const dialog = UI.layer(body, {
      title: editing ? '编辑任务 · ' + task.name : '新建报表任务',
      size: 'wide',
      footer: [
        { label: '取消', onClick: function (ctx) { ctx.close(); } },
        { label: '保存', kind: 'primary', onClick: function (ctx) {
            const form = UI.readForm(ctx.body);
            const payload = {
              name: form.name,
              dashboard_id: Number(form.dashboard_id),
              period: form.period,
              run_time: form.run_time || '09:00',
              weekday: Number(form.weekday),
              monthday: Number(form.monthday),
              receivers: form.receivers,
              formats: form.formats,
              status: Number(form.status)
            };
            if (!payload.name) {
              UI.toast('请填写任务名称', 'err');
              return;
            }
            const request = editing ? Api.put('/reports/tasks/' + task.id, payload) : Api.post('/reports/tasks', payload);
            request.then(function () {
              UI.toast(editing ? '任务已更新' : '任务已创建', 'ok');
              ctx.close();
              done();
            }).catch(App.toastError);
          } }
      ]
    });
    return dialog;
  }

  Views.reports = {
    title: '报表订阅',
    sub: '按日、周、月把看板快照推送成本地文件',
    render: function (container) {
      container.innerHTML =
        '<div class="page-head"><div><h2>报表订阅</h2>' +
          '<p>定时快照会生成 HTML 与 CSV 文件，保存在本机报表目录</p></div><div class="grow"></div>' +
          '<div class="btn-row" id="rp-actions"></div></div>' +
        '<div id="rp-stats" class="grid cols-4 mb-12"></div>' +
        '<div class="card mb-12"><div class="card-head"><h3>报表任务</h3><div class="grow"></div>' +
          '<span class="small muted" id="rp-scheduler"></span></div>' +
          '<div class="card-body tight" id="rp-tasks"></div></div>' +
        '<div class="grid cols-2">' +
          '<div class="card"><div class="card-head"><h3>生成记录</h3><div class="grow"></div>' +
            '<button class="btn sm ghost" id="rp-refresh-log">刷新</button></div>' +
            '<div class="card-body tight" id="rp-logs"></div></div>' +
          '<div class="card"><div class="card-head"><h3>推送说明</h3></div>' +
            '<div class="card-body small muted" style="line-height:2">' +
              '<div>1. 调度器按任务配置计算下一次执行时间，到点自动生成快照。</div>' +
              '<div>2. 快照文件默认落在数据目录下的 reports 子目录，按日期分文件夹。</div>' +
              '<div>3. 可在任务里填写接收人，用于线下流转登记；如需对接邮件或 Webhook，可在系统设置里登记地址。</div>' +
              '<div>4. 生成记录里保留耗时与文件路径，便于排查取数异常。</div>' +
            '</div></div>' +
        '</div>';

      const tasksHolder = container.querySelector('#rp-tasks');
      const logsHolder = container.querySelector('#rp-logs');
      const statsHolder = container.querySelector('#rp-stats');
      let dashboards = [];

      const loadStats = function () {
        Api.get('/reports/stats').then(function (data) {
          const cards = [
            { label: '报表任务', value: data.tasks || 0, tone: 'brand', unit: '个' },
            { label: '启用任务', value: data.active || 0, tone: 'teal', unit: '个' },
            { label: '今日生成', value: data.today || 0, tone: 'amber', unit: '份' },
            { label: '失败次数', value: data.failed || 0, tone: data.failed ? 'rose' : 'teal', unit: '次' }
          ];
          statsHolder.innerHTML = cards.map(function (card) {
            return '<div class="kpi tone-' + card.tone + '"><div class="k-label">' + card.label +
              '</div><div class="k-value">' + UI.num(card.value, 0) + '<small>' + card.unit + '</small></div></div>';
          }).join('');
          const scheduler = data.scheduler || {};
          container.querySelector('#rp-scheduler').textContent =
            (scheduler.running ? '调度器运行中' : '调度器已停止') + ' · 队列 ' + (scheduler.queued || 0) + ' 项';
        }).catch(function (err) {
          UI.error(statsHolder, err.message);
        });
      };

      const loadLogs = function () {
        UI.loading(logsHolder, '正在读取生成记录');
        Api.get('/reports/logs', { limit: 30 }).then(function (data) {
          const columns = [
            { key: 'task_name', label: '任务' },
            { key: 'status', label: '结果', render: function (row) {
                return row.status === 'success' ? UI.tag('成功', 'teal') : UI.tag('失败', 'rose');
              } },
            { key: 'started_at', label: '开始时间', render: function (row) { return UI.esc(UI.time(row.started_at)); } },
            { key: 'cost_ms', label: '耗时', align: 'right', render: function (row) { return UI.num(row.cost_ms, 0) + ' ms'; } },
            { key: 'message', label: '说明', render: function (row) { return '<span class="small muted">' + UI.esc(row.message || '-') + '</span>'; } },
            { key: 'file', label: '文件', render: function (row) {
                if (!row.file_path) return '-';
                return '<span class="op" data-file="' + UI.esc(row.file_path) + '">下载</span>';
              } }
          ];
          logsHolder.innerHTML = UI.table(columns, data.rows || [], { empty: '还没有生成记录' });
          logsHolder.querySelectorAll('[data-file]').forEach(function (element) {
            element.addEventListener('click', function () {
              Api.get('/reports/download', { file: element.getAttribute('data-file') }).then(function (data) {
                Api.saveBase64(data.name, data.content_base64);
                UI.toast('已开始下载 ' + data.name, 'ok');
              }).catch(App.toastError);
            });
          });
        }).catch(function (err) {
          UI.error(logsHolder, err.message);
        });
      };

      const loadTasks = function () {
        UI.loading(tasksHolder, '正在读取报表任务');
        Api.get('/reports/tasks').then(function (data) {
          const rows = data.rows || [];
          const columns = [
            { key: 'name', label: '任务', render: function (row) {
                return '<div style="font-weight:500">' + UI.esc(row.name) + '</div>' +
                  '<div class="small muted">' + UI.esc(row.dashboard_name || '') + '</div>';
              } },
            { key: 'period_text', label: '周期' },
            { key: 'receivers', label: '接收人', render: function (row) { return UI.esc(row.receivers || '本机'); } },
            { key: 'next_run_at', label: '下次执行', render: function (row) { return UI.esc(UI.time(row.next_run_at)); } },
            { key: 'last_run_at', label: '上次执行', render: function (row) { return UI.esc(UI.time(row.last_run_at)); } },
            { key: 'status', label: '状态', render: function (row) {
                return row.status ? UI.tag('启用', 'teal') : UI.tag('停用', 'grey');
              } },
            { key: 'op', label: '操作', render: function (row) {
                const parts = ['<span class="op" data-act="preview" data-id="' + row.id + '">预览</span>'];
                if (App.can('report.manage')) {
                  parts.push('<span class="op" data-act="run" data-id="' + row.id + '">立即生成</span>');
                  parts.push('<span class="op" data-act="edit" data-id="' + row.id + '">编辑</span>');
                  parts.push('<span class="op danger" data-act="del" data-id="' + row.id + '">删除</span>');
                }
                return parts.join('');
              } }
          ];
          tasksHolder.innerHTML = UI.table(columns, rows, { empty: '还没有报表任务' });
          tasksHolder.querySelectorAll('[data-act]').forEach(function (element) {
            element.addEventListener('click', function () {
              const id = Number(element.getAttribute('data-id'));
              const row = rows.find(function (item) { return item.id === id; });
              const act = element.getAttribute('data-act');
              if (act === 'preview') openPreview(row);
              else if (act === 'edit') openTaskDialog(rows, dashboards, row, loadTasks);
              else if (act === 'run') {
                element.textContent = '生成中…';
                Api.post('/reports/tasks/' + id + '/run', {}).then(function (result) {
                  UI.toast('生成完成：' + result.sections + ' 个组件，耗时 ' + result.cost_ms + ' ms', 'ok');
                  loadTasks();
                  loadLogs();
                  loadStats();
                }).catch(function (err) {
                  UI.toast(err.message, 'err');
                  element.textContent = '立即生成';
                });
              } else if (act === 'del') {
                UI.confirm('删除报表任务「' + row.name + '」？', { danger: true }).then(function (ok) {
                  if (!ok) return;
                  Api.del('/reports/tasks/' + id).then(function () {
                    UI.toast('任务已删除', 'ok');
                    loadTasks();
                    loadStats();
                  }).catch(App.toastError);
                });
              }
            });
          });
        }).catch(function (err) {
          UI.error(tasksHolder, err.message);
        });
      };

      const actionHolder = container.querySelector('#rp-actions');
      if (App.can('report.manage')) {
        const button = document.createElement('button');
        button.className = 'btn primary';
        button.textContent = '＋ 新建报表任务';
        button.addEventListener('click', function () {
          if (!dashboards.length) {
            UI.toast('请先创建看板', 'err');
            return;
          }
          openTaskDialog([], dashboards, null, function () {
            loadTasks();
            loadStats();
          });
        });
        actionHolder.appendChild(button);
      }
      container.querySelector('#rp-refresh-log').addEventListener('click', loadLogs);

      Api.get('/dashboards').then(function (data) {
        dashboards = data.rows || [];
        loadTasks();
        loadStats();
        loadLogs();
      }).catch(function (err) {
        UI.error(tasksHolder, err.message);
      });
    }
  };
})();
