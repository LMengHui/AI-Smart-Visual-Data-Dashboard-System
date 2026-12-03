(function () {
  const Views = window.Views || (window.Views = {});
  const AGG_MAP = { sum: '求和', avg: '平均', count: '计数', count_distinct: '去重计数', max: '最大值', min: '最小值' };

  function datasetOptions(datasets) {
    return (datasets || []).map(function (item) {
      return { value: item.id, label: item.name };
    });
  }

  function openMetricDialog(datasets, metric, done) {
    const editing = !!metric;
    const datasetId = metric ? metric.dataset_id : (datasets[0] ? datasets[0].id : '');
    const body =
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('指标名称', UI.input('name', metric ? metric.name : '', 'placeholder="例如：投放消耗"')) +
        UI.field('指标编码', UI.input('code', metric ? metric.code : '', 'placeholder="例如：media_cost"')) +
      '</div>' +
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('所属数据集', UI.select('dataset_id', datasetOptions(datasets), datasetId)) +
        UI.field('指标类型', UI.select('metric_type', [
          { value: 'atomic', label: '原子指标（直接聚合字段）' },
          { value: 'derived', label: '派生指标（公式计算）' }
        ], metric ? metric.metric_type : 'atomic')) +
      '</div>' +
      '<div id="metric-atomic">' +
        '<div class="grid cols-2" style="gap:12px">' +
          UI.field('数值字段', '<select class="select" name="field"></select>') +
          UI.field('聚合方式', UI.select('agg', Object.keys(AGG_MAP).map(function (key) {
            return { value: key, label: AGG_MAP[key] };
          }), metric ? metric.agg : 'sum')) +
        '</div>' +
      '</div>' +
      '<div id="metric-derived" class="hidden">' +
        UI.field('计算公式', '<textarea class="textarea" name="formula" rows="3" placeholder="例如：media_click / media_impression * 100"></textarea>',
          '支持加减乘除与括号，引用同数据集的字段或指标编码') +
        '<div class="row mb-12"><button class="btn sm" id="metric-validate">校验公式</button>' +
        '<span class="small muted" id="metric-validate-tip"></span></div>' +
      '</div>' +
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('单位', UI.input('unit', metric ? metric.unit : '', 'placeholder="元 / % / 次"')) +
        UI.field('小数位', UI.input('decimals', metric ? metric.decimals : 2, 'type="number" min="0" max="4"')) +
      '</div>' +
      UI.field('口径说明', '<textarea class="textarea" name="caliber" rows="2" placeholder="说明取数范围与计算方式">' +
        UI.esc(metric ? metric.caliber || '' : '') + '</textarea>');

    const dialog = UI.layer(body, {
      title: editing ? '编辑指标 · ' + metric.name : '新建指标',
      size: 'wide',
      footer: [
        { label: '取消', onClick: function (ctx) { ctx.close(); } },
        { label: editing ? '保存' : '创建', kind: 'primary', onClick: function (ctx) {
            const form = UI.readForm(ctx.body);
            const payload = {
              name: form.name,
              code: form.code,
              dataset_id: Number(form.dataset_id),
              metric_type: form.metric_type,
              agg: form.agg,
              unit: form.unit,
              decimals: Number(form.decimals || 2),
              caliber: form.caliber,
              status: 1
            };
            if (form.metric_type === 'derived') payload.formula = form.formula;
            else payload.field = form.field;
            if (!payload.name || !payload.code) {
              UI.toast('指标名称与编码不能为空', 'err');
              return;
            }
            const request = editing ? Api.put('/metrics/' + metric.id, payload) : Api.post('/metrics', payload);
            request.then(function () {
              UI.toast(editing ? '指标已更新' : '指标已创建', 'ok');
              ctx.close();
              done();
            }).catch(App.toastError);
          } }
      ]
    });

    const typeSelect = dialog.body.querySelector('[name="metric_type"]');
    const datasetSelect = dialog.body.querySelector('[name="dataset_id"]');
    const fieldSelect = dialog.body.querySelector('[name="field"]');
    const atomicBox = dialog.body.querySelector('#metric-atomic');
    const derivedBox = dialog.body.querySelector('#metric-derived');
    const formulaInput = dialog.body.querySelector('[name="formula"]');
    if (metric && metric.formula) formulaInput.value = metric.formula;

    const loadFields = function (current) {
      const id = Number(datasetSelect.value);
      fieldSelect.innerHTML = '<option value="">加载中…</option>';
      Api.get('/datasets/' + id + '/fields').then(function (data) {
        const fields = (data.rows || []).filter(function (item) {
          return item.data_type === 'number' || item.data_type === 'date' || item.is_metric;
        });
        fieldSelect.innerHTML = fields.map(function (item) {
          const selected = current && current === item.field ? ' selected' : '';
          return '<option value="' + UI.esc(item.field) + '"' + selected + '>' +
            UI.esc(item.label || item.field) + '（' + UI.esc(item.field) + '）</option>';
        }).join('') || '<option value="">该数据集没有数值字段</option>';
      }).catch(function (err) {
        fieldSelect.innerHTML = '<option value="">' + UI.esc(err.message) + '</option>';
      });
    };

    const syncType = function () {
      const isDerived = typeSelect.value === 'derived';
      atomicBox.classList.toggle('hidden', isDerived);
      derivedBox.classList.toggle('hidden', !isDerived);
    };

    typeSelect.addEventListener('change', syncType);
    datasetSelect.addEventListener('change', function () {
      loadFields('');
    });
    dialog.body.querySelector('#metric-validate').addEventListener('click', function () {
      const tip = dialog.body.querySelector('#metric-validate-tip');
      const datasetIdValue = Number(datasetSelect.value);
      tip.textContent = '校验中…';
      Api.post('/metrics/validate', { dataset_id: datasetIdValue, formula: formulaInput.value }).then(function (data) {
        const refs = (data.result && data.result.refs) || [];
        tip.innerHTML = '<span style="color:#0b8378">公式可用，引用 ' + refs.length + ' 项：' + UI.esc(refs.join('、')) + '</span>';
      }).catch(function (err) {
        tip.innerHTML = '<span style="color:#e5484d">' + UI.esc(err.message) + '</span>';
      });
    });

    syncType();
    loadFields(metric ? metric.field : '');
    return dialog;
  }

  function openTestDialog(metric) {
    const dialog = UI.layer(
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('起始日期', UI.input('start', '', 'type="date"')) +
        UI.field('结束日期', UI.input('end', '', 'type="date"')) +
      '</div>' +
      '<div class="small muted mb-12">测试会真实执行一次聚合查询，返回合计值与执行 SQL，便于确认口径。</div>' +
      '<div id="metric-test-result"></div>',
      {
        title: '指标试算 · ' + metric.name,
        size: 'wide',
        footer: [
          { label: '关闭', onClick: function (ctx) { ctx.close(); } },
          { label: '执行试算', kind: 'primary', onClick: function (ctx) {
              const form = UI.readForm(ctx.body);
              const holder = ctx.body.querySelector('#metric-test-result');
              UI.loading(holder, '正在执行聚合查询');
              Api.post('/metrics/' + metric.id + '/test', {
                start: form.start,
                end: form.end,
                period: 'day'
              }).then(function (data) {
                holder.innerHTML = '<div class="grid cols-3" style="gap:10px">' +
                    '<div class="kpi tone-brand"><div class="k-label">合计值</div><div class="k-value">' + UI.esc(data.text) +
                    '<small>' + UI.esc(metric.unit || '') + '</small></div></div>' +
                    '<div class="kpi tone-teal"><div class="k-label">返回行数</div><div class="k-value">' + (data.rows || []).length + '</div></div>' +
                    '<div class="kpi tone-amber"><div class="k-label">执行耗时</div><div class="k-value">' + UI.num(data.cost_ms, 0) + '<small>ms</small></div></div>' +
                  '</div>' +
                  '<div class="small muted mt-12 mb-8">执行 SQL</div>' +
                  '<pre class="log-view" style="max-height:160px">' + UI.esc(data.sql || '') + '</pre>';
              }).catch(function (err) {
                UI.error(holder, err.message);
              });
            } }
        ]
      }
    );
    return dialog;
  }

  Views.metrics = {
    title: '指标中心',
    sub: '维护原子指标与派生指标口径，保证多张看板同源同口径',
    render: function (container) {
      container.innerHTML =
        '<div class="page-head"><div><h2>指标中心</h2>' +
          '<p>原子指标先聚合、派生指标二次计算，是看板与报表的统一口径来源</p></div><div class="grow"></div>' +
          '<div class="btn-row" id="mt-actions"></div></div>' +
        '<div id="mt-summary" class="grid cols-4 mb-12"></div>' +
        '<div class="filter-bar">' +
          '<div class="search">⌕<input id="mt-keyword" placeholder="搜索指标名称或编码"></div>' +
          '<select class="select" id="mt-type"><option value="">全部类型</option>' +
            '<option value="atomic">原子指标</option><option value="derived">派生指标</option></select>' +
          '<select class="select" id="mt-dataset"><option value="">全部数据集</option></select>' +
          '<div class="grow"></div><span class="small muted" id="mt-count"></span>' +
        '</div>' +
        '<div class="card"><div class="card-body tight" id="mt-table"></div></div>';

      const tableHolder = container.querySelector('#mt-table');
      const summaryHolder = container.querySelector('#mt-summary');
      const keyword = container.querySelector('#mt-keyword');
      const typeSelect = container.querySelector('#mt-type');
      const datasetSelect = container.querySelector('#mt-dataset');
      let datasets = [];

      const renderSummary = function (summary) {
        const cards = [
          { label: '指标总数', value: summary.total || 0, tone: 'brand' },
          { label: '原子指标', value: summary.atomic || 0, tone: 'teal' },
          { label: '派生指标', value: summary.derived || 0, tone: 'violet' },
          { label: '数据集数量', value: datasets.length, tone: 'amber' }
        ];
        summaryHolder.innerHTML = cards.map(function (card) {
          return '<div class="kpi tone-' + card.tone + '"><div class="k-label">' + card.label +
            '</div><div class="k-value">' + UI.num(card.value, 0) + '<small>个</small></div></div>';
        }).join('');
      };

      const load = function () {
        UI.loading(tableHolder, '正在读取指标');
        Api.get('/metrics', {
          keyword: keyword.value.trim(),
          type: typeSelect.value,
          dataset_id: datasetSelect.value
        }).then(function (data) {
          const rows = data.rows || [];
          container.querySelector('#mt-count').textContent = '共 ' + rows.length + ' 个指标';
          renderSummary(data.summary || {});
          const columns = [
            { key: 'name', label: '指标', render: function (row) {
                return '<div style="font-weight:500">' + UI.esc(row.name) + '</div>' +
                  '<div class="small muted mono">' + UI.esc(row.code) + '</div>';
              } },
            { key: 'metric_type', label: '类型', render: function (row) {
                return row.metric_type === 'derived' ? UI.tag('派生', 'violet') : UI.tag('原子', 'teal');
              } },
            { key: 'dataset_name', label: '数据集', render: function (row) { return UI.esc(row.dataset_name || row.dataset_id); } },
            { key: 'definition', label: '口径', render: function (row) {
                if (row.metric_type === 'derived') return '<span class="mono small">' + UI.esc(row.formula) + '</span>';
                return '<span class="mono small">' + UI.esc((row.agg || '') + '(' + (row.field || '') + ')') + '</span>';
              } },
            { key: 'unit', label: '单位', render: function (row) { return UI.esc(row.unit || '-'); } },
            { key: 'status', label: '状态', render: function (row) {
                return row.status ? UI.tag('启用', 'teal') : UI.tag('停用', 'grey');
              } },
            { key: 'op', label: '操作', render: function (row) {
                const parts = ['<span class="op" data-act="test" data-id="' + row.id + '">试算</span>'];
                if (App.can('metric.manage')) {
                  parts.push('<span class="op" data-act="edit" data-id="' + row.id + '">编辑</span>');
                  parts.push('<span class="op danger" data-act="del" data-id="' + row.id + '">删除</span>');
                }
                return parts.join('');
              } }
          ];
          tableHolder.innerHTML = UI.table(columns, rows, { empty: '还没有定义指标' });
          tableHolder.querySelectorAll('[data-act]').forEach(function (element) {
            element.addEventListener('click', function () {
              const id = Number(element.getAttribute('data-id'));
              const row = rows.find(function (item) { return item.id === id; });
              const act = element.getAttribute('data-act');
              if (act === 'test') openTestDialog(row);
              else if (act === 'edit') openMetricDialog(datasets, row, load);
              else if (act === 'del') {
                UI.confirm('删除指标「' + row.name + '」后，引用它的看板组件将失去数据。', { danger: true }).then(function (ok) {
                  if (!ok) return;
                  Api.del('/metrics/' + id).then(function () {
                    UI.toast('指标已删除', 'ok');
                    load();
                  }).catch(App.toastError);
                });
              }
            });
          });
        }).catch(function (err) {
          UI.error(tableHolder, err.message);
        });
      };

      const actionHolder = container.querySelector('#mt-actions');
      const createButton = document.createElement('button');
      createButton.className = 'btn primary';
      createButton.textContent = '＋ 新建指标';
      createButton.addEventListener('click', function () {
        if (!datasets.length) {
          UI.toast('请先接入数据集', 'err');
          return;
        }
        openMetricDialog(datasets, null, load);
      });
      if (App.can('metric.manage')) actionHolder.appendChild(createButton);

      Api.get('/datasets').then(function (data) {
        datasets = data.rows || [];
        datasetSelect.innerHTML = '<option value="">全部数据集</option>' + datasets.map(function (item) {
          return '<option value="' + item.id + '">' + UI.esc(item.name) + '</option>';
        }).join('');
        load();
      }).catch(function (err) {
        UI.error(tableHolder, err.message);
      });

      keyword.addEventListener('input', UI.debounce(load, 300));
      typeSelect.addEventListener('change', load);
      datasetSelect.addEventListener('change', load);
    }
  };
})();
