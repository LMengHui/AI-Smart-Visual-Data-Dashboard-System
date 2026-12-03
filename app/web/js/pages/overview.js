(function () {
  const Views = window.Views || (window.Views = {});

  function dayRange(days) {
    const end = new Date();
    const start = new Date(end.getTime() - (days - 1) * 86400000);
    const format = function (date) {
      const pad = function (value) {
        return value < 10 ? '0' + value : String(value);
      };
      return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate());
    };
    return { start: format(start), end: format(end) };
  }

  function dateFieldOf(fields) {
    const found = (fields || []).find(function (item) {
      return item.data_type === 'date';
    });
    return found ? found.field : '';
  }

  function widgetQuery(datasetId, metrics, dimensions, range) {
    return {
      dataset_id: datasetId,
      metrics: metrics,
      dimensions: dimensions,
      filters: [],
      time: dimensions.length ? { field: range.field, start: range.start, end: range.end, period: 'day' } : null,
      limit: 400
    };
  }

  function renderKpis(target, data) {
    const metrics = data.metrics || {};
    const dashboards = data.dashboards || {};
    const alerts = data.alerts || {};
    const datasets = data.datasets || {};
    const cards = [
      { label: '接入数据集', value: datasets.datasets || 0, unit: '个', foot: '字段 ' + (datasets.fields || 0) + ' · 记录 ' + UI.compact(datasets.rows || 0), tone: 'brand' },
      { label: '指标口径', value: metrics.total || 0, unit: '个', foot: '原子 ' + (metrics.atomic || 0) + ' · 派生 ' + (metrics.derived || 0), tone: 'teal' },
      { label: '看板数量', value: dashboards.total || 0, unit: '张', foot: '已发布 ' + (dashboards.published || 0) + ' · 草稿 ' + (dashboards.draft || 0), tone: 'amber' },
      { label: '待处理告警', value: alerts.open || 0, unit: '条', foot: '严重 ' + (alerts.critical || 0) + ' · 今日 ' + (alerts.today || 0), tone: alerts.open ? 'rose' : 'teal' }
    ];
    target.innerHTML = '<div class="grid cols-4">' + cards.map(function (card) {
      return '<div class="kpi tone-' + card.tone + '">' +
        '<div class="k-label">' + card.label + '</div>' +
        '<div class="k-value">' + UI.num(card.value, 0) + '<small>' + card.unit + '</small></div>' +
        '<div class="k-foot">' + UI.esc(card.foot) + '</div>' +
        '</div>';
    }).join('') + '</div>';
  }

  function renderAlerts(target, rows) {
    if (!rows || !rows.length) {
      target.innerHTML = '<div class="empty">当前没有待处理告警</div>';
      return;
    }
    target.innerHTML = rows.map(function (row) {
      const levelKind = row.level === 'critical' ? 'rose' : row.level === 'warn' ? 'amber' : 'brand';
      return '<div class="alert-item">' +
        '<div class="ai-main">' +
          '<div class="ai-title">' + UI.esc(row.rule_name) + UI.tag(row.level_text || row.level, levelKind) +
            UI.tag(row.handle_text || row.handle_status, 'grey') + '</div>' +
          '<div class="ai-meta">指标 ' + UI.esc(row.metric_name) + ' 触发值 <b>' + UI.num(row.trigger_value, 2) +
            '</b> · 阈值 ' + UI.num(row.threshold, 2) + '</div>' +
        '</div>' +
        '<div class="ai-time">' + UI.esc(UI.time(row.fired_at)) + '</div>' +
      '</div>';
    }).join('');
  }

  function renderOps(target, data) {
    const performance = data.performance || {};
    const scheduler = data.scheduler || {};
    const storage = data.storage || {};
    const rows = [
      { name: '查询总数', detail: UI.num(performance.total || 0, 0) + ' 次 · 缓存命中 ' + UI.num(performance.cache_hits || 0, 0) },
      { name: '平均耗时', detail: UI.num(performance.avg_ms || 0, 0) + ' ms · 最慢 ' + UI.num(performance.max_ms || 0, 0) + ' ms' },
      { name: '调度队列', detail: (scheduler.running ? '运行中' : '已停止') + ' · 待执行 ' + (scheduler.queued || 0) + ' 项' },
      { name: '数据库', detail: UI.esc(storage.bytes || '-') + ' · ' + (storage.tables || 0) + ' 张表' },
      { name: '报表任务', detail: '共 ' + ((data.reports || {}).tasks || 0) + ' 个 · 今日生成 ' + ((data.reports || {}).today || 0) + ' 份' }
    ];
    target.innerHTML = rows.map(function (row) {
      return '<div class="status-line"><span class="dot ok"></span><span class="name">' + row.name +
        '</span><span class="detail">' + row.detail + '</span></div>';
    }).join('');
  }

  function renderRecent(target, rows) {
    const columns = [
      { key: 'created_at', label: '时间', render: function (row) { return UI.esc(UI.time(row.created_at)); } },
      { key: 'account', label: '账号' },
      { key: 'action', label: '操作' },
      { key: 'module', label: '模块' },
      { key: 'target', label: '对象', render: function (row) { return UI.esc(row.target || '-'); } }
    ];
    target.innerHTML = UI.table(columns, (rows || []).slice(0, 6), { empty: '暂无操作记录' });
  }

  function answerTable(plan) {
    const rows = plan.rows || [];
    if (!rows.length) return '<div class="empty">所选区间暂无数据</div>';
    const query = plan.query || {};
    const dims = query.dimensions || [];
    const codes = query.metrics || [];
    const labels = {};
    (plan.metrics || []).forEach(function (item) {
      labels[item.code] = item.name + (item.unit ? '（' + item.unit + '）' : '');
    });
    const columns = dims.map(function (field, index) {
      return {
        key: field,
        label: index === 0 && plan.dimension ? (plan.dimension.label || field) : '日期',
        render: function (row) {
          return UI.esc(String(row[field] === null || row[field] === undefined ? '-' : row[field]));
        }
      };
    });
    codes.forEach(function (code) {
      columns.push({
        key: code,
        label: labels[code] || code,
        num: true,
        render: function (row) { return UI.num(row[code], 2); }
      });
    });
    return UI.table(columns, rows, { empty: '所选区间暂无数据' });
  }

  function downloadExport(meta) {
    Api.get('/exports/download', { name: meta.name }).then(function (data) {
      const binary = window.atob(data.content_base64);
      const buffer = new Uint8Array(binary.length);
      for (let index = 0; index < binary.length; index += 1) buffer[index] = binary.charCodeAt(index);
      const blob = new Blob([buffer], { type: meta.mime || 'application/octet-stream' });
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = data.name;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(link.href);
      UI.toast('已导出 ' + data.name, 'ok');
    }).catch(function (err) {
      UI.toast(err.message, 'err');
    });
  }

  function exportAnswer(plan, format) {
    const query = plan.query || {};
    Api.post('/exports', {
      dataset_id: query.dataset_id,
      metrics: query.metrics,
      dimensions: query.dimensions,
      time: query.time,
      limit: 2000,
      format: format,
      title: plan.dataset.name + '-问数结果'
    }).then(downloadExport).catch(function (err) {
      UI.toast(err.message, 'err');
    });
  }

  function showAnswer(question, plan) {
    const dataset = plan.dataset || {};
    const metrics = (plan.metrics || []).map(function (item) {
      return item.name;
    }).join('、');
    const range = plan.time || {};
    UI.layer(
      '<div class="stack">' +
        '<div class="ii-text" style="font-size:13px;color:var(--ink)">' + UI.esc(plan.answer || '') + '</div>' +
        '<div class="row wrap small muted">' + UI.tag(dataset.name || '数据集', 'grey') +
          UI.tag(metrics || '指标', 'brand') + UI.tag(range.label || '区间', 'violet') +
          (plan.dimension ? UI.tag('维度 ' + plan.dimension.label, 'teal') : '') +
          UI.tag((plan.cost_ms || 0) + ' ms', 'grey') + '</div>' +
        '<div class="table-wrap">' + answerTable(plan) + '</div>' +
        '<details class="small"><summary class="muted">查看执行方式</summary>' +
          '<pre class="digest-text">' + UI.esc(plan.explain || '') + '</pre>' +
          '<pre class="digest-text">' + UI.esc(plan.sql || '') + '</pre></details>' +
      '</div>',
      {
        title: '智能问数 · ' + question,
        size: 'wide',
        footer: [
          { label: '导出 CSV', onClick: function () { exportAnswer(plan, 'csv'); } },
          { label: '导出 Excel', onClick: function () { exportAnswer(plan, 'xlsx'); } },
          { label: '关闭', kind: 'primary', onClick: function (ctx) { ctx.close(); } }
        ]
      }
    );
  }

  Views.overview = {
    title: '运营概览',
    sub: '四域指标、看板发布与告警处置的整体运行情况',
    render: function (container, state) {
      container.innerHTML =
        '<div class="page-head"><div><h2>运营概览</h2>' +
          '<p>覆盖媒体投放、商务合作、推广拉新与算力资源四类经营数据</p></div>' +
          '<div class="top-search"><input class="input" id="ov-ask" placeholder="直接问：近30天媒体投放消耗按渠道看"></div>' +
          '<div class="grow"></div><div class="btn-row" id="ov-refresh"></div></div>' +
        '<div class="stack">' +
          '<div id="ov-kpis"></div>' +
          '<div class="split">' +
            '<div class="stack">' +
              '<div class="card"><div class="card-head"><h3>近 30 日投放消耗与成交金额</h3>' +
                '<span class="sub">媒体投放 · 按日聚合</span><div class="grow"></div>' +
                '<span class="tag brand" id="ov-range"></span></div>' +
                '<div class="card-body"><div id="ov-trend" style="height:260px"></div></div></div>' +
              '<div class="card"><div class="card-head"><h3>渠道消耗结构</h3>' +
                '<span class="sub">同一口径下的渠道占比</span></div>' +
                '<div class="card-body"><div id="ov-channel" style="height:240px"></div></div></div>' +
            '</div>' +
            '<div class="stack">' +
              '<div class="card"><div class="card-head"><h3>智能洞察</h3><div class="grow"></div>' +
                '<span class="tag teal" id="ov-insight-tag">自动解读</span></div>' +
                '<div class="card-body tight" id="ov-insight"></div></div>' +
              '<div class="card"><div class="card-head"><h3>告警动态</h3><div class="grow"></div>' +
                '<span class="tag rose" id="ov-alert-tag">待处理</span></div>' +
                '<div class="card-body tight" id="ov-alerts"></div></div>' +
              '<div class="card"><div class="card-head"><h3>运行状态</h3></div>' +
                '<div class="card-body" id="ov-ops"></div></div>' +
            '</div>' +
          '</div>' +
          '<div class="card"><div class="card-head"><h3>最近操作</h3><div class="grow"></div>' +
            '<span class="sub">来自审计日志</span></div>' +
            '<div class="card-body tight" id="ov-recent"></div></div>' +
        '</div>';

      const refreshButton = document.createElement('button');
      refreshButton.className = 'btn';
      refreshButton.textContent = '刷新数据';
      refreshButton.addEventListener('click', function () {
        Views.overview.render(container, state);
      });
      container.querySelector('#ov-refresh').appendChild(refreshButton);

      const digestButton = document.createElement('button');
      digestButton.className = 'btn primary';
      digestButton.textContent = '生成经营日报';
      digestButton.addEventListener('click', function () {
        digestButton.disabled = true;
        digestButton.textContent = '正在汇总…';
        Api.post('/digest', {}).then(function (data) {
          UI.layer(
            '<pre class="digest-text">' + UI.esc(data.text || '') + '</pre>' +
            '<div class="small muted">文件：' + UI.esc((data.files || {}).html || '') + '</div>',
            {
              title: '经营日报 · ' + data.day,
              size: 'wide',
              footer: [{ label: '关闭', kind: 'primary', onClick: function (ctx) { ctx.close(); } }]
            }
          );
        }).catch(function (err) {
          UI.toast(err.message, 'err');
        }).finally(function () {
          digestButton.disabled = false;
          digestButton.textContent = '生成经营日报';
        });
      });
      container.querySelector('#ov-refresh').appendChild(digestButton);

      const askInput = container.querySelector('#ov-ask');
      askInput.addEventListener('keydown', function (event) {
        if (event.key !== 'Enter') return;
        const question = askInput.value.trim();
        if (!question) {
          UI.toast('请先输入要问的问题', 'err');
          return;
        }
        askInput.disabled = true;
        Api.post('/ask', { question: question }).then(function (plan) {
          showAnswer(question, plan);
        }).catch(function (err) {
          UI.toast(err.message, 'err');
        }).finally(function () {
          askInput.disabled = false;
        });
      });
      Api.get('/ask/suggest').then(function (data) {
        const first = ((data.rows || [])[0] || {}).question;
        if (first) askInput.placeholder = '直接问：' + first;
      }).catch(function () {
        return null;
      });

      UI.loading(container.querySelector('#ov-insight'), '正在生成洞察');
      Api.get('/insights/overview', { days: 30 }).then(function (data) {
        const items = data.items || [];
        if (!items.length) {
          container.querySelector('#ov-insight').innerHTML = '<div class="empty">指标在所选区间内保持平稳</div>';
          return;
        }
        container.querySelector('#ov-insight').innerHTML = items.slice(0, 4).map(function (item) {
          const kind = item.level === 'critical' ? 'rose' : item.level === 'warn' ? 'amber' : 'brand';
          return '<div class="insight-item"><div class="ii-head">' + UI.tag(item.dataset || '数据集', 'grey') +
            UI.tag(item.title, kind) + '</div><div class="ii-text">' + UI.esc(item.text || '') + '</div></div>';
        }).join('');
      }).catch(function (err) {
        UI.error(container.querySelector('#ov-insight'), err.message);
      });

      UI.loading(container.querySelector('#ov-kpis'), '正在汇总经营概览');
      Api.get('/system/overview').then(function (data) {
        renderKpis(container.querySelector('#ov-kpis'), data);
        renderAlerts(container.querySelector('#ov-alerts'), data.alerts_recent || []);
        renderOps(container.querySelector('#ov-ops'), data);
        renderRecent(container.querySelector('#ov-recent'), data.recent || []);
        const alertTag = container.querySelector('#ov-alert-tag');
        if (alertTag) alertTag.textContent = '待处理 ' + ((data.alerts || {}).open || 0) + ' 条';
      }).catch(function (err) {
        UI.error(container.querySelector('#ov-kpis'), err.message);
      });

      const range = dayRange(30);
      container.querySelector('#ov-range').textContent = range.start + ' 至 ' + range.end;

      Api.get('/datasets', { group: 'media' }).then(function (data) {
        const dataset = (data.rows || [])[0];
        if (!dataset) throw new Error('尚未接入媒体投放数据集');
        return Api.get('/metrics/options/' + dataset.id).then(function (options) {
          const field = dateFieldOf(options.fields);
          const metrics = (options.metrics || []).filter(function (item) {
            return item.metric_type === 'atomic';
          });
          const preferred = ['media_cost', 'media_revenue'];
          const picked = preferred.map(function (code) {
            return metrics.find(function (item) {
              return item.code === code;
            });
          }).filter(Boolean);
          const trendMetrics = (picked.length === preferred.length ? picked : metrics.slice(0, 2)).map(function (item) {
            return item.code;
          });
          if (!field || !trendMetrics.length) throw new Error('数据集缺少日期字段或指标');
          return Api.post('/widgets/data', {
            widget: {
              type: 'line',
              title: '核心指标趋势',
              options: { theme: 'light', smooth: true },
              query: widgetQuery(dataset.id, trendMetrics, [field], { field: field, start: range.start, end: range.end })
            }
          }).then(function (payload) {
            Charts.render(container.querySelector('#ov-trend'), payload, { hideTitle: true });
          }).then(function () {
            return Api.post('/widgets/data', {
              widget: {
                type: 'donut',
                title: '渠道消耗结构',
                options: { theme: 'light' },
                query: widgetQuery(dataset.id, [trendMetrics[0]], ['channel'], { field: field, start: range.start, end: range.end })
              }
            });
          }).then(function (payload) {
            Charts.render(container.querySelector('#ov-channel'), payload, { hideTitle: true });
          });
        });
      }).catch(function (err) {
        UI.error(container.querySelector('#ov-trend'), err.message);
        UI.error(container.querySelector('#ov-channel'), err.message);
      });
    }
  };
})();
