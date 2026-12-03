(function () {
  const Views = window.Views || (window.Views = {});
  const LEVELS = [
    { value: 'info', label: '提示' },
    { value: 'warn', label: '警告' },
    { value: 'critical', label: '严重' }
  ];
  const CONDITIONS = [
    { value: 'threshold', label: '静态阈值' },
    { value: 'mom', label: '环比偏离' },
    { value: 'yoy', label: '同比偏离' },
    { value: 'volatility', label: '波动率' },
    { value: 'streak', label: '连续周期不达标' }
  ];

  function levelTag(level) {
    if (level === 'critical') return UI.tag('严重', 'rose');
    if (level === 'warn') return UI.tag('警告', 'amber');
    return UI.tag('提示', 'brand');
  }

  function openRuleDialog(metrics, rule, done) {
    const editing = !!rule;
    const metricOptions = metrics.map(function (item) {
      return { value: item.id, label: item.name + '（' + item.code + '）' };
    });
    const body =
      UI.field('规则名称', UI.input('name', rule ? rule.name : '', 'placeholder="例如：投放消耗日环比异常"')) +
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('监控指标', UI.select('metric_id', metricOptions, rule ? rule.metric_id : (metrics[0] ? metrics[0].id : ''))) +
        UI.field('触发条件', UI.select('condition_type', CONDITIONS, rule ? rule.condition_type : 'threshold')) +
      '</div>' +
      '<div class="grid cols-3" style="gap:12px">' +
        UI.field('比较符', UI.select('operator', ['>', '>=', '<', '<=', '='].map(function (op) {
          return { value: op, label: op };
        }), rule ? rule.operator : '>')) +
        UI.field('阈值', UI.input('threshold', rule ? rule.threshold : 0, 'type="number" step="0.01"')) +
        UI.field('告警级别', UI.select('level', LEVELS, rule ? rule.level : 'warn')) +
      '</div>' +
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('连续周期数', UI.input('window_n', rule ? rule.window_n : 3, 'type="number" min="1" max="12"'), '“连续周期不达标”使用') +
        UI.field('静默分钟', UI.input('silence_min', rule ? rule.silence_min : 60, 'type="number" min="0"')) +
      '</div>' +
      UI.field('接收人', UI.input('receivers', rule ? rule.receivers : '', 'placeholder="运营组, 投放组"'), '告警记录会记录接收组，用于线下跟进') +
      UI.field('状态', UI.select('status', [{ value: 1, label: '启用' }, { value: 0, label: '停用' }], rule ? rule.status : 1));
    const dialog = UI.layer(body, {
      title: editing ? '编辑规则 · ' + rule.name : '新建告警规则',
      size: 'wide',
      footer: [
        { label: '取消', onClick: function (ctx) { ctx.close(); } },
        { label: '保存', kind: 'primary', onClick: function (ctx) {
            const form = UI.readForm(ctx.body);
            const metric = metrics.find(function (item) {
              return String(item.id) === String(form.metric_id);
            });
            const payload = {
              name: form.name,
              metric_id: Number(form.metric_id),
              metric_code: metric ? metric.code : '',
              condition_type: form.condition_type,
              operator: form.operator,
              threshold: Number(form.threshold),
              level: form.level,
              window_n: Number(form.window_n),
              silence_min: Number(form.silence_min),
              receivers: form.receivers,
              status: Number(form.status)
            };
            if (!payload.name) {
              UI.toast('请填写规则名称', 'err');
              return;
            }
            const request = editing ? Api.put('/alerts/rules/' + rule.id, payload) : Api.post('/alerts/rules', payload);
            request.then(function () {
              UI.toast(editing ? '规则已更新' : '规则已创建', 'ok');
              ctx.close();
              done();
            }).catch(App.toastError);
          } }
      ]
    });
    return dialog;
  }

  function openRecord(record) {
    const detail = record.detail || {};
    const series = (detail.series || []).slice(-14);
    UI.layer(
      '<div class="grid cols-3" style="gap:10px">' +
        '<div class="kpi tone-rose"><div class="k-label">触发值</div><div class="k-value">' + UI.num(record.trigger_value, 2) + '</div></div>' +
        '<div class="kpi tone-amber"><div class="k-label">阈值</div><div class="k-value">' + UI.num(record.threshold, 2) + '</div></div>' +
        '<div class="kpi tone-brand"><div class="k-label">级别</div><div class="k-value" style="font-size:18px">' +
          UI.esc(record.level_text || record.level) + '</div></div>' +
      '</div>' +
      '<div class="small muted mt-12" style="line-height:2">' +
        '规则：' + UI.esc(record.rule_name) + '<br>' +
        '指标：' + UI.esc(record.metric_name) + '<br>' +
        '触发时间：' + UI.esc(UI.time(record.fired_at)) + '<br>' +
        '处理状态：' + UI.esc(record.handle_text) + (record.handle_by ? ' · ' + UI.esc(record.handle_by) : '') + '<br>' +
        '判定说明：' + UI.esc(detail.condition_text || '-') +
      '</div>' +
      (series.length ? '<div class="small muted mt-12 mb-8">最近 ' + series.length + ' 个周期取值</div>' +
        '<div id="record-chart" style="height:200px"></div>' : ''),
      {
        title: '告警详情',
        size: 'wide',
        footer: [
          { label: '忽略', onClick: function (ctx) {
              Api.post('/alerts/records/' + record.id + '/handle', { status: 'ignored' }).then(function () {
                UI.toast('已忽略该告警', 'ok');
                ctx.close();
                window.location.reload();
              }).catch(App.toastError);
            } },
          { label: '确认并关闭', kind: 'primary', onClick: function (ctx) {
              Api.post('/alerts/records/' + record.id + '/handle', { status: 'closed' }).then(function () {
                UI.toast('告警已关闭', 'ok');
                ctx.close();
                window.location.reload();
              }).catch(App.toastError);
            } }
        ]
      }
    );
    const chartHolder = document.getElementById('record-chart');
    if (chartHolder && series.length) {
      Charts.render(chartHolder, {
        option: {
          grid: { left: 48, right: 16, top: 20, bottom: 28 },
          xAxis: { type: 'category', data: series.map(function (item) { return item.key; }), axisLabel: { fontSize: 10 } },
          yAxis: { type: 'value', axisLabel: { fontSize: 10 } },
          tooltip: { trigger: 'axis' },
          series: [{ type: 'line', data: series.map(function (item) { return item.value; }), smooth: true, symbolSize: 4 }]
        },
        meta: { kind: 'line' }
      }, { hideTitle: true });
    }
  }

  Views.alerts = {
    title: '告警中心',
    sub: '阈值、环比、同比、波动率与连续周期五类规则定时巡检',
    render: function (container) {
      container.innerHTML =
        '<div class="page-head"><div><h2>告警中心</h2>' +
          '<p>规则命中后写入告警记录，可确认、忽略或关闭，并在概览页展示</p></div><div class="grow"></div>' +
          '<div class="btn-row" id="al-actions"></div></div>' +
        '<div id="al-stats" class="grid cols-4 mb-12"></div>' +
        '<div class="split">' +
          '<div class="stack">' +
            '<div class="card"><div class="card-head"><h3>告警规则</h3><div class="grow"></div>' +
              '<span class="small muted">启用中的规则会进入调度队列</span></div>' +
              '<div class="card-body tight" id="al-rules"></div></div>' +
            '<div class="card"><div class="card-head"><h3>告警记录</h3><div class="grow"></div>' +
              '<select class="select sm" id="al-status"><option value="">全部状态</option>' +
                '<option value="open">未处理</option><option value="ack">已确认</option>' +
                '<option value="ignored">已忽略</option><option value="closed">已关闭</option></select></div>' +
              '<div class="card-body tight" id="al-records"></div></div>' +
          '</div>' +
          '<div class="card" style="align-self:start"><div class="card-head"><h3>规则说明</h3></div>' +
            '<div class="card-body small muted" style="line-height:2">' +
              '<div><b>静态阈值</b>：指标最近一期与阈值比较，适合有明确红线的指标。</div>' +
              '<div><b>环比 / 同比</b>：与上一期或去年同期比较，识别异常波动幅度。</div>' +
              '<div><b>波动率</b>：窗口内标准差除以均值，衡量指标稳定性。</div>' +
              '<div><b>连续周期</b>：连续 N 期满足条件才触发，降低瞬时噪声干扰。</div>' +
              '<div class="mt-12">规则命中后会按静默分钟去重，避免同一问题反复告警。</div>' +
            '</div></div>' +
        '</div>';

      const statsHolder = container.querySelector('#al-stats');
      const rulesHolder = container.querySelector('#al-rules');
      const recordsHolder = container.querySelector('#al-records');
      const statusSelect = container.querySelector('#al-status');
      let metrics = [];

      const loadStats = function () {
        Api.get('/alerts/stats').then(function (data) {
          const cards = [
            { label: '待处理告警', value: data.open || 0, tone: data.open ? 'rose' : 'teal' },
            { label: '其中严重', value: data.critical || 0, tone: 'amber' },
            { label: '今日触发', value: data.today || 0, tone: 'brand' },
            { label: '启用规则', value: data.rules || 0, tone: 'teal' }
          ];
          statsHolder.innerHTML = cards.map(function (card) {
            return '<div class="kpi tone-' + card.tone + '"><div class="k-label">' + card.label +
              '</div><div class="k-value">' + UI.num(card.value, 0) + '<small>条</small></div></div>';
          }).join('');
        }).catch(function (err) {
          UI.error(statsHolder, err.message);
        });
      };

      const loadRules = function () {
        UI.loading(rulesHolder, '正在读取规则');
        Api.get('/alerts/rules').then(function (data) {
          const rows = data.rows || [];
          const columns = [
            { key: 'name', label: '规则', render: function (row) {
                return '<div style="font-weight:500">' + UI.esc(row.name) + '</div>' +
                  '<div class="small muted">' + UI.esc(row.metric_name || '') + '</div>';
              } },
            { key: 'condition', label: '条件', render: function (row) {
                const text = (CONDITIONS.find(function (item) { return item.value === row.condition_type; }) || {}).label || row.condition_type;
                return '<span class="small">' + UI.esc(text) + ' ' + UI.esc(row.operator) + ' ' + UI.num(row.threshold, 2) + '</span>';
              } },
            { key: 'level', label: '级别', render: function (row) { return levelTag(row.level); } },
            { key: 'silence_min', label: '静默', align: 'right', render: function (row) { return row.silence_min + ' 分'; } },
            { key: 'status', label: '状态', render: function (row) { return row.status ? UI.tag('启用', 'teal') : UI.tag('停用', 'grey'); } },
            { key: 'op', label: '操作', render: function (row) {
                const parts = ['<span class="op" data-act="dry" data-id="' + row.id + '">试算</span>'];
                if (App.can('alert.manage')) {
                  parts.push('<span class="op" data-act="toggle" data-id="' + row.id + '">' + (row.status ? '停用' : '启用') + '</span>');
                  parts.push('<span class="op" data-act="edit" data-id="' + row.id + '">编辑</span>');
                  parts.push('<span class="op danger" data-act="del" data-id="' + row.id + '">删除</span>');
                }
                return parts.join('');
              } }
          ];
          rulesHolder.innerHTML = UI.table(columns, rows, { empty: '还没有配置告警规则' });
          rulesHolder.querySelectorAll('[data-act]').forEach(function (element) {
            element.addEventListener('click', function () {
              const id = Number(element.getAttribute('data-id'));
              const row = rows.find(function (item) { return item.id === id; });
              const act = element.getAttribute('data-act');
              if (act === 'edit') openRuleDialog(metrics, row, loadRules);
              else if (act === 'toggle') {
                Api.post('/alerts/rules/' + id + '/toggle', { status: row.status ? 0 : 1 }).then(function () {
                  UI.toast('规则状态已切换', 'ok');
                  loadRules();
                  loadStats();
                }).catch(App.toastError);
              } else if (act === 'del') {
                UI.confirm('删除规则「' + row.name + '」？', { danger: true }).then(function (ok) {
                  if (!ok) return;
                  Api.del('/alerts/rules/' + id).then(function () {
                    UI.toast('规则已删除', 'ok');
                    loadRules();
                    loadStats();
                  }).catch(App.toastError);
                });
              } else if (act === 'dry') {
                Api.post('/alerts/rules/' + id + '/dry-run', {}).then(function (detail) {
                  const series = (detail.series || []).slice(-14);
                  UI.layer('<div class="small muted mb-8" style="line-height:2">' +
                      '当前取值：<b>' + UI.num(detail.value, 2) + '</b>　阈值：' + UI.num(detail.threshold, 2) + '<br>' +
                      '判定说明：' + UI.esc(detail.condition_text || '-') + '<br>' +
                      '是否命中：' + (detail.fired ? UI.tag('命中', 'rose') : UI.tag('未命中', 'teal')) +
                    '</div>' + (series.length ? '<div id="dry-chart" style="height:200px"></div>' : ''),
                    { title: '规则试算 · ' + row.name, size: 'wide' });
                  const holder = document.getElementById('dry-chart');
                  if (holder && series.length) {
                    Charts.render(holder, {
                      option: {
                        grid: { left: 46, right: 16, top: 18, bottom: 26 },
                        xAxis: { type: 'category', data: series.map(function (item) { return item.key; }), axisLabel: { fontSize: 10 } },
                        yAxis: { type: 'value', axisLabel: { fontSize: 10 } },
                        tooltip: { trigger: 'axis' },
                        series: [{ type: 'line', data: series.map(function (item) { return item.value; }), smooth: true, symbolSize: 4 }]
                      },
                      meta: { kind: 'line' }
                    }, { hideTitle: true });
                  }
                }).catch(App.toastError);
              }
            });
          });
        }).catch(function (err) {
          UI.error(rulesHolder, err.message);
        });
      };

      const loadRecords = function () {
        UI.loading(recordsHolder, '正在读取告警记录');
        Api.get('/alerts/records', { status: statusSelect.value, limit: 40 }).then(function (data) {
          const rows = data.rows || [];
          const columns = [
            { key: 'rule_name', label: '告警', render: function (row) {
                return '<div style="font-weight:500">' + UI.esc(row.rule_name) + '</div>' +
                  '<div class="small muted">' + UI.esc(row.metric_name) + '</div>';
              } },
            { key: 'trigger_value', label: '触发值', align: 'right', render: function (row) { return UI.num(row.trigger_value, 2); } },
            { key: 'level', label: '级别', render: function (row) { return levelTag(row.level); } },
            { key: 'fired_at', label: '时间', render: function (row) { return UI.esc(UI.time(row.fired_at)); } },
            { key: 'handle_status', label: '状态', render: function (row) {
                const kind = row.handle_status === 'open' ? 'rose' : row.handle_status === 'closed' ? 'teal' : 'grey';
                return UI.tag(row.handle_text, kind);
              } },
            { key: 'op', label: '操作', render: function (row) {
                return '<span class="op" data-record="' + row.id + '">查看</span>';
              } }
          ];
          recordsHolder.innerHTML = UI.table(columns, rows, { empty: '没有匹配的告警记录' });
          recordsHolder.querySelectorAll('[data-record]').forEach(function (element) {
            element.addEventListener('click', function () {
              const id = Number(element.getAttribute('data-record'));
              const row = rows.find(function (item) { return item.id === id; });
              openRecord(row);
            });
          });
        }).catch(function (err) {
          UI.error(recordsHolder, err.message);
        });
      };

      const actionHolder = container.querySelector('#al-actions');
      if (App.can('alert.manage')) {
        const createButton = document.createElement('button');
        createButton.className = 'btn primary';
        createButton.textContent = '＋ 新建规则';
        createButton.addEventListener('click', function () {
          if (!metrics.length) {
            UI.toast('请先定义指标', 'err');
            return;
          }
          openRuleDialog(metrics, null, function () {
            loadRules();
            loadStats();
          });
        });
        const scanButton = document.createElement('button');
        scanButton.className = 'btn';
        scanButton.textContent = '立即巡检';
        scanButton.addEventListener('click', function () {
          scanButton.disabled = true;
          Api.post('/alerts/scan', { force: true }).then(function (result) {
            UI.toast('巡检完成：扫描 ' + result.scanned + ' 条规则，命中 ' + (result.fired || []).length + ' 条', 'ok');
            loadStats();
            loadRecords();
          }).catch(App.toastError).finally(function () {
            scanButton.disabled = false;
          });
        });
        actionHolder.appendChild(createButton);
        actionHolder.appendChild(scanButton);
        const notifyButton = document.createElement('button');
        notifyButton.className = 'btn';
        notifyButton.textContent = '通知通道';
        notifyButton.addEventListener('click', function () {
          Api.get('/notify/stats').then(function (data) {
            const stats = data.stats || {};
            const channels = stats.channels || {};
            const lines = (data.recent || []).slice(0, 8).map(function (item) {
              return UI.tag(item.channel || '-', 'brand') + ' ' +
                '<span class="small">' + UI.esc((item.text || '').split('\n')[0]) + '</span>';
            });
            const dialog = UI.layer(
              '<div class="stack">' +
                '<div class="small muted">启用通道：' + UI.esc((stats.active || []).join('、') || '未配置') +
                  '　累计 ' + (stats.total || 0) + ' 条，今日 ' + (stats.today || 0) + ' 条</div>' +
                '<div class="small muted">通道分布：' + (Object.keys(channels).map(function (key) {
                  return key + ' ' + channels[key];
                }).join('　') || '-') + '</div>' +
                '<div class="notify-list">' + (lines.join('<br>') || '<span class="muted">暂无通知记录</span>') + '</div>' +
                '<div class="row"><button class="btn sm" id="nt-test">测试文件通道</button>' +
                  '<span class="small muted">测试消息写入 data/notify 目录，用于确认通知链路通畅</span></div>' +
              '</div>',
              { title: '告警通知通道', size: 'wide' }
            );
            dialog.body.querySelector('#nt-test').addEventListener('click', function () {
              Api.post('/notify/test', { channel: 'file' }).then(function (result) {
                UI.toast(result.ok ? '测试通知已写入' : result.message, result.ok ? 'ok' : 'err');
              }).catch(App.toastError);
            });
          }).catch(App.toastError);
        });
        actionHolder.appendChild(notifyButton);
      }

      statusSelect.addEventListener('change', loadRecords);
      Api.get('/metrics').then(function (data) {
        metrics = data.rows || [];
      }).catch(function () {
        metrics = [];
      });
      loadStats();
      loadRules();
      loadRecords();
    }
  };
})();
