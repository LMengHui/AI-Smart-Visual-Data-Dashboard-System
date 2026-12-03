(function () {
  const Views = window.Views || (window.Views = {});
  const CHART_GLYPH = {
    line: '📈', area: '◪', bar: '▥', stack_bar: '▤', pie: '◔', donut: '◍',
    funnel: '▽', radar: '✦', kpi: '▣', table: '▦', text: 'T', divider: '—'
  };
  const CHART_NAME = {
    line: '折线图', area: '面积图', bar: '柱状图', stack_bar: '堆叠柱图', pie: '饼图',
    donut: '环形图', funnel: '漏斗图', radar: '雷达图', kpi: '指标卡', table: '明细表',
    text: '文本', divider: '分割线'
  };

  function state() {
    return {
      dashboard: null,
      pageIndex: 0,
      page: null,
      selectedId: '',
      datasets: [],
      fields: [],
      metrics: [],
      metaCharts: ((App.state.meta || {}).charts || []),
      cellW: 60,
      rowH: 24
    };
  }

  function widgetById(ctx, id) {
    return (ctx.page.widgets || []).find(function (item) {
      return item.id === id;
    });
  }

  function renderBox(ctx, widget, body) {
    const box = document.createElement('div');
    box.className = 'widget-box' + (widget.id === ctx.selectedId ? ' selected' : '');
    box.setAttribute('data-widget', widget.id);
    box.style.left = (widget.x * ctx.cellW + 4) + 'px';
    box.style.top = (widget.y * ctx.rowH + 4) + 'px';
    box.style.width = (widget.w * ctx.cellW - 8) + 'px';
    box.style.height = (widget.h * ctx.rowH - 8) + 'px';
    box.innerHTML = '<div class="wb-head"><span class="name">' + UI.esc(widget.title) + '</span>' +
      '<span class="tag">' + UI.esc(CHART_NAME[widget.type] || widget.type) + '</span></div>' +
      '<div class="wb-body"><div></div></div><span class="wb-resize"></span>';
    const holder = box.querySelector('.wb-body > div');
    body.appendChild(box);
    return { box: box, holder: holder };
  }

  function loadWidget(ctx, widget, holder) {
    if (widget.type === 'text' || widget.type === 'divider') {
      Charts.render(holder, { meta: { kind: widget.type, text: (widget.options || {}).content || widget.title }, option: { kind: widget.type } }, { dark: true, hideTitle: true });
      return;
    }
    if (!widget.query) {
      holder.innerHTML = '<div class="board-empty">未绑定数据，右侧配置查询</div>';
      return;
    }
    holder.innerHTML = '<div class="board-empty">取数中…</div>';
    Api.post('/widgets/data', { widget: widget, cache: false }).then(function (payload) {
      Charts.render(holder, payload, { dark: true, hideTitle: true });
    }).catch(function (err) {
      holder.innerHTML = '<div class="board-empty">' + UI.esc(err.message) + '</div>';
    });
  }

  function drawCanvas(ctx, stage) {
    stage.innerHTML = '';
    const canvas = document.createElement('div');
    canvas.className = 'canvas';
    const widgets = ctx.page.widgets || [];
    const maxY = widgets.reduce(function (peak, item) {
      return Math.max(peak, item.y + item.h);
    }, 12);
    canvas.style.width = '100%';
    canvas.style.height = (maxY * ctx.rowH + 16) + 'px';
    canvas.innerHTML = '<div class="canvas-grid"></div>';
    stage.appendChild(canvas);
    ctx.cellW = Math.max(50, canvas.clientWidth / 12);
    widgets.forEach(function (widget) {
      const built = renderBox(ctx, widget, canvas);
      loadWidget(ctx, widget, built.holder);
      built.box.addEventListener('click', function (event) {
        event.stopPropagation();
        selectWidget(ctx, widget.id, stage);
      });
      bindMove(ctx, widget, built.box, stage);
      bindResize(ctx, widget, built.box, stage);
    });
    canvas.addEventListener('click', function () {
      ctx.selectedId = '';
      drawCanvas(ctx, stage);
      paintInspector(ctx);
    });
  }

  function bindMove(ctx, widget, box, stage) {
    const head = box.querySelector('.wb-head');
    head.addEventListener('mousedown', function (event) {
      if (event.button !== 0) return;
      event.preventDefault();
      const startX = event.clientX;
      const startY = event.clientY;
      const originX = widget.x;
      const originY = widget.y;
      box.classList.add('dragging');
      const move = function (evt) {
        const dx = Math.round((evt.clientX - startX) / ctx.cellW);
        const dy = Math.round((evt.clientY - startY) / ctx.rowH);
        const nextX = Math.min(Math.max(0, originX + dx), 12 - widget.w);
        const nextY = Math.max(0, originY + dy);
        box.style.left = (nextX * ctx.cellW + 4) + 'px';
        box.style.top = (nextY * ctx.rowH + 4) + 'px';
        box.dataset.x = String(nextX);
        box.dataset.y = String(nextY);
      };
      const up = function () {
        document.removeEventListener('mousemove', move);
        document.removeEventListener('mouseup', up);
        box.classList.remove('dragging');
        const nextX = Number(box.dataset.x);
        const nextY = Number(box.dataset.y);
        if (isNaN(nextX) || isNaN(nextY)) {
          drawCanvas(ctx, stage);
          return;
        }
        widget.x = nextX;
        widget.y = nextY;
        persistWidget(ctx, widget).then(function () {
          drawCanvas(ctx, stage);
        }).catch(App.toastError);
      };
      document.addEventListener('mousemove', move);
      document.addEventListener('mouseup', up);
    });
  }

  function bindResize(ctx, widget, box, stage) {
    const handle = box.querySelector('.wb-resize');
    handle.addEventListener('mousedown', function (event) {
      event.preventDefault();
      event.stopPropagation();
      const startX = event.clientX;
      const startY = event.clientY;
      const originW = widget.w;
      const originH = widget.h;
      const move = function (evt) {
        const dw = Math.round((evt.clientX - startX) / ctx.cellW);
        const dh = Math.round((evt.clientY - startY) / ctx.rowH);
        const nextW = Math.min(Math.max(2, originW + dw), 12 - widget.x);
        const nextH = Math.max(4, originH + dh);
        box.style.width = (nextW * ctx.cellW - 8) + 'px';
        box.style.height = (nextH * ctx.rowH - 8) + 'px';
        box.dataset.w = String(nextW);
        box.dataset.h = String(nextH);
      };
      const up = function () {
        document.removeEventListener('mousemove', move);
        document.removeEventListener('mouseup', up);
        const nextW = Number(box.dataset.w);
        const nextH = Number(box.dataset.h);
        if (isNaN(nextW) || isNaN(nextH)) {
          drawCanvas(ctx, stage);
          return;
        }
        widget.w = nextW;
        widget.h = nextH;
        persistWidget(ctx, widget).then(function () {
          drawCanvas(ctx, stage);
          paintInspector(ctx);
        }).catch(App.toastError);
      };
      document.addEventListener('mousemove', move);
      document.addEventListener('mouseup', up);
    });
  }

  function persistWidget(ctx, widget) {
    return Api.put('/dashboards/' + ctx.dashboard.id + '/pages/' + ctx.page.id + '/widgets/' + widget.id, widget)
      .then(function (data) {
        const stored = data.widget;
        const target = widgetById(ctx, stored.id);
        if (target) Object.assign(target, stored);
        return stored;
      });
  }

  function selectWidget(ctx, id, stage) {
    ctx.selectedId = id;
    drawCanvas(ctx, stage);
    paintInspector(ctx);
  }

  function paintInspector(ctx) {
    const holder = document.getElementById('inspector');
    if (!holder) return;
    const widget = widgetById(ctx, ctx.selectedId);
    const charts = ctx.metaCharts.length ? ctx.metaCharts : Object.keys(CHART_NAME).map(function (key) {
      return { type: key, name: CHART_NAME[key] };
    });
    const typeOptions = charts.map(function (item) {
      return { value: item.type, label: item.name };
    });
    if (!widget) {
      holder.innerHTML = '<div class="inspector-section"><h4>页面</h4>' +
        '<div class="small muted" style="line-height:2">在画布上选中组件后可以调整标题、图表类型与查询口径；拖动组件标题移动位置，拖右下角改尺寸。</div></div>' +
        '<div class="inspector-section"><h4>页签</h4>' +
        '<div class="small muted">名称：' + UI.esc(ctx.page.name) + '</div>' +
        '<div class="small muted">组件：' + (ctx.page.widgets || []).length + ' 个</div></div>';
      return;
    }
    const query = widget.query || {};
    const datasetId = query.dataset_id || (ctx.datasets[0] ? ctx.datasets[0].id : '');
    const datasetOptions = ctx.datasets.map(function (item) {
      return { value: item.id, label: item.name };
    });
    const metricChips = (ctx.metrics || []).map(function (item) {
      const on = (query.metrics || []).indexOf(item.code) >= 0;
      return '<span class="metric-chip' + (on ? ' on' : '') + '" data-metric="' + UI.esc(item.code) + '">' +
        UI.esc(item.name) + '</span>';
    }).join('');
    const dimOptions = [{ value: '', label: '不分组（单值）' }].concat((ctx.fields || []).filter(function (item) {
      return item.is_dim || item.data_type === 'date' || item.data_type === 'text';
    }).map(function (item) {
      return { value: item.field, label: (item.label || item.field) + '（' + item.field + '）' };
    }));
    const timeField = (ctx.fields || []).find(function (item) {
      return item.data_type === 'date';
    });
    holder.innerHTML =
      '<div class="inspector-section"><h4>基础</h4>' +
        UI.field('组件标题', '<input class="input wide" id="ins-title" value="' + UI.esc(widget.title) + '">') +
        UI.field('图表类型', UI.select('ins-type', typeOptions, widget.type, 'id="ins-type"')) +
        '<div class="small muted">尺寸：' + widget.w + ' 列 × ' + widget.h + ' 行　位置：(' + widget.x + ', ' + widget.y + ')</div>' +
      '</div>' +
      (widget.type === 'text' ? '<div class="inspector-section"><h4>文本内容</h4>' +
        '<textarea class="textarea wide" id="ins-text" rows="4">' + UI.esc((widget.options || {}).content || '') + '</textarea></div>' :
      '<div class="inspector-section"><h4>数据</h4>' +
        UI.field('数据集', UI.select('ins-dataset', datasetOptions, datasetId, 'id="ins-dataset"')) +
        '<div class="field"><label>指标（可多选）</label><div class="metric-list" id="ins-metrics">' + (metricChips || '<span class="small muted">请选择数据集</span>') + '</div></div>' +
        UI.field('分组维度', UI.select('ins-dim', dimOptions, (query.dimensions || [])[0] || '', 'id="ins-dim"')) +
        UI.field('时间粒度', UI.select('ins-period', [
          { value: 'day', label: '按日' }, { value: 'week', label: '按周' }, { value: 'month', label: '按月' }
        ], (query.time || {}).period || 'day', 'id="ins-period"')) +
        '<div class="field-row">' +
          UI.field('数据条数', '<input class="input wide" id="ins-limit" type="number" min="10" max="2000" value="' + (query.limit || 200) + '">') +
          UI.field('饼图取前 N', '<input class="input wide" id="ins-top" type="number" min="3" max="20" value="' + ((widget.options || {}).top || 8) + '">') +
        '</div>' +
        (timeField ? '<div class="small muted">时间字段：' + UI.esc(timeField.field) + '，默认取数据集最近 30 天。</div>' : '') +
      '</div>' +
      '<div class="inspector-section"><h4>操作</h4>' +
        '<div class="btn-row"><button class="btn primary" id="ins-apply">应用配置</button>' +
        '<button class="btn" id="ins-copy">复制组件</button>' +
        '<button class="btn danger" id="ins-del">删除组件</button></div>' +
      '</div>');

    holder.querySelectorAll('[data-metric]').forEach(function (chip) {
      chip.addEventListener('click', function () {
        chip.classList.toggle('on');
      });
    });
    const datasetSelect = holder.querySelector('#ins-dataset');
    if (datasetSelect) {
      datasetSelect.addEventListener('change', function (event) {
        loadDatasetMeta(ctx, Number(event.target.value)).then(function () {
          widget.query = null;
          paintInspector(ctx);
        }).catch(App.toastError);
      });
    }
    holder.querySelector('#ins-apply').addEventListener('click', function () {
      widget.title = holder.querySelector('#ins-title').value.trim() || widget.title;
      widget.type = holder.querySelector('#ins-type').value;
      if (widget.type === 'text') {
        widget.options = Object.assign({}, widget.options, { content: holder.querySelector('#ins-text').value });
        widget.query = null;
      } else {
        const datasetIdNext = Number(holder.querySelector('#ins-dataset').value);
        const metrics = [];
        holder.querySelectorAll('.metric-chip.on').forEach(function (chip) {
          metrics.push(chip.getAttribute('data-metric'));
        });
        if (!metrics.length) {
          UI.toast('至少选择一个指标', 'err');
          return;
        }
        const dim = holder.querySelector('#ins-dim').value;
        const period = holder.querySelector('#ins-period').value;
        const timeMeta = (ctx.fields || []).find(function (item) {
          return item.data_type === 'date';
        });
        widget.query = {
          dataset_id: datasetIdNext,
          metrics: metrics,
          dimensions: dim ? [dim] : [],
          filters: (widget.query || {}).filters || [],
          time: dim && timeMeta ? { field: timeMeta.field, start: timeRange().start, end: timeRange().end, period: period } : null,
          limit: Number(holder.querySelector('#ins-limit').value || 200)
        };
        widget.options = Object.assign({}, widget.options, { top: Number(holder.querySelector('#ins-top').value || 8) });
      }
      persistWidget(ctx, widget).then(function () {
        UI.toast('组件已更新', 'ok');
        const stage = document.getElementById('stage');
        drawCanvas(ctx, stage);
        paintInspector(ctx);
      }).catch(App.toastError);
    });
    holder.querySelector('#ins-copy').addEventListener('click', function () {
      Api.post('/dashboards/' + ctx.dashboard.id + '/pages/' + ctx.page.id + '/widgets', {
        widget: Object.assign({}, widget, { title: widget.title + ' 副本' })
      }).then(function () {
        reloadPage(ctx);
        UI.toast('组件已复制', 'ok');
      }).catch(App.toastError);
    });
    holder.querySelector('#ins-del').addEventListener('click', function () {
      UI.confirm('删除组件「' + widget.title + '」？').then(function (ok) {
        if (!ok) return;
        Api.del('/dashboards/' + ctx.dashboard.id + '/pages/' + ctx.page.id + '/widgets/' + widget.id).then(function () {
          ctx.selectedId = '';
          reloadPage(ctx);
          UI.toast('组件已删除', 'ok');
        }).catch(App.toastError);
      });
    });
  }

  function timeRange() {
    const end = new Date();
    const start = new Date(end.getTime() - 29 * 86400000);
    const fmt = function (date) {
      const pad = function (value) { return value < 10 ? '0' + value : String(value); };
      return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate());
    };
    return { start: fmt(start), end: fmt(end) };
  }

  function loadDatasetMeta(ctx, datasetId) {
    return Api.get('/metrics/options/' + datasetId).then(function (data) {
      ctx.metrics = data.metrics || [];
      ctx.fields = data.fields || [];
      ctx.currentDataset = datasetId;
      return data;
    });
  }

  function reloadPage(ctx) {
    return Api.get('/dashboards/' + ctx.dashboard.id).then(function (data) {
      ctx.dashboard = data;
      const pages = data.pages || [];
      const page = pages[Math.min(ctx.pageIndex, pages.length - 1)];
      if (!page) throw new Error('看板没有页签');
      ctx.page = Object.assign({}, page.dsl || {}, { id: page.id, name: page.name });
      ctx.pageIndex = pages.indexOf(page);
      const stage = document.getElementById('stage');
      if (stage) drawCanvas(ctx, stage);
      paintPageBar(ctx);
      paintInspector(ctx);
      return data;
    });
  }

  function paintPageBar(ctx) {
    const holder = document.getElementById('pagebar');
    if (!holder) return;
    const pages = ctx.dashboard.pages || [];
    holder.innerHTML = pages.map(function (page, index) {
      return '<span class="metric-chip' + (index === ctx.pageIndex ? ' on' : '') + '" data-page="' + page.id + '">' +
        UI.esc(page.name) + '</span>';
    }).join('') + '<span class="metric-chip" id="page-add">＋ 页签</span>';
    holder.querySelectorAll('[data-page]').forEach(function (chip) {
      chip.addEventListener('click', function () {
        const id = Number(chip.getAttribute('data-page'));
        ctx.pageIndex = pages.findIndex(function (item) { return item.id === id; });
        ctx.selectedId = '';
        reloadPage(ctx);
      });
    });
    holder.querySelector('#page-add').addEventListener('click', function () {
      UI.layer(UI.field('页签名', UI.input('name', '第 ' + (pages.length + 1) + ' 页')), {
        title: '新增页签',
        size: 'narrow',
        footer: [
          { label: '取消', onClick: function (dialog) { dialog.close(); } },
          { label: '创建', kind: 'primary', onClick: function (dialog) {
              const form = UI.readForm(dialog.body);
              Api.post('/dashboards/' + ctx.dashboard.id + '/pages', { name: form.name }).then(function () {
                UI.toast('页签已创建', 'ok');
                dialog.close();
                reloadPage(ctx);
              }).catch(App.toastError);
            } }
        ]
      });
    });
  }

  function paintPalette(ctx, stage) {
    const holder = document.getElementById('palette');
    const charts = ctx.metaCharts.length ? ctx.metaCharts : Object.keys(CHART_NAME).map(function (key) {
      return { type: key, name: CHART_NAME[key] };
    });
    const groups = [
      { name: '趋势与对比', types: ['line', 'area', 'bar', 'stack_bar'] },
      { name: '占比与转化', types: ['pie', 'donut', 'funnel', 'radar'] },
      { name: '指标与明细', types: ['kpi', 'table'] },
      { name: '版式', types: ['text', 'divider'] }
    ];
    holder.innerHTML = groups.map(function (group) {
      const items = charts.filter(function (chart) {
        return group.types.indexOf(chart.type) >= 0;
      }).map(function (chart) {
        return '<div class="pal-item" data-type="' + chart.type + '">' +
          '<span class="glyph">' + (CHART_GLYPH[chart.type] || '◈') + '</span><span>' + UI.esc(chart.name) + '</span></div>';
      }).join('');
      return '<div class="pal-group">' + group.name + '</div>' + items;
    }).join('') +
      '<div class="pal-group">从数据集推荐</div>' +
      '<div style="padding:0 10px 16px">' +
        '<select class="select wide" id="pal-dataset">' + ctx.datasets.map(function (item) {
          return '<option value="' + item.id + '">' + UI.esc(item.name) + '</option>';
        }).join('') + '</select>' +
        '<button class="btn block mt-8" id="pal-recommend">自动生成推荐图表</button>' +
      '</div>';

    holder.querySelectorAll('[data-type]').forEach(function (item) {
      item.addEventListener('click', function () {
        addWidget(ctx, { type: item.getAttribute('data-type'), title: CHART_NAME[item.getAttribute('data-type')] }, stage);
      });
    });
    holder.querySelector('#pal-recommend').addEventListener('click', function () {
      const datasetId = Number(holder.querySelector('#pal-dataset').value);
      Api.get('/datasets/' + datasetId + '/best-widget', { index: (ctx.page.widgets || []).length }).then(function (widget) {
        return Api.post('/dashboards/' + ctx.dashboard.id + '/pages/' + ctx.page.id + '/widgets', { widget: widget }).then(function () {
          return reloadPage(ctx);
        });
      }).then(function () {
        UI.toast('已按数据集推荐生成图表', 'ok');
      }).catch(App.toastError);
    });
  }

  function addWidget(ctx, base, stage) {
    const widgets = ctx.page.widgets || [];
    const y = widgets.reduce(function (peak, item) {
      return Math.max(peak, item.y + item.h);
    }, 0);
    const widget = {
      type: base.type,
      title: base.title,
      x: 0,
      y: y,
      w: base.type === 'kpi' ? 3 : base.type === 'text' || base.type === 'divider' ? 12 : 6,
      h: base.type === 'kpi' ? 6 : base.type === 'text' ? 4 : base.type === 'divider' ? 3 : 10,
      options: {},
      query: null
    };
    if (widget.type === 'text') widget.options = { content: '在此输入说明文字' };
    Api.post('/dashboards/' + ctx.dashboard.id + '/pages/' + ctx.page.id + '/widgets', { widget: widget })
      .then(function (data) {
        reloadPage(ctx).then(function () {
          ctx.selectedId = data.widget.id;
          drawCanvas(ctx, stage);
          paintInspector(ctx);
        });
      }).catch(App.toastError);
  }

  function savePage(ctx) {
    return Api.put('/dashboards/' + ctx.dashboard.id + '/pages/' + ctx.page.id, {
      page: {
        canvas: ctx.page.canvas,
        widgets: ctx.page.widgets,
        filters: ctx.page.filters || [],
        refresh_seconds: ctx.page.refresh_seconds || 0
      }
    });
  }

  Views.designer = {
    title: '看板设计器',
    sub: '',
    render: function (container, options) {
      const ctx = state();
      container.innerHTML = '<div class="empty">正在加载看板配置…</div>';
      Api.get('/dashboards/' + options.id).then(function (data) {
        ctx.dashboard = data;
        const pages = data.pages || [];
        if (!pages.length) throw new Error('看板没有页签，请先在管理页创建页签');
        ctx.page = Object.assign({}, pages[0].dsl || {}, { id: pages[0].id, name: pages[0].name });
        ctx.datasets = [];
        container.innerHTML =
          '<div class="page-head"><div><h2>' + UI.esc(data.name) + '</h2>' +
            '<p>' + UI.esc(data.description || '拖拽组件、配置查询后发布') + '</p></div><div class="grow"></div>' +
            '<div class="btn-row" id="dz-actions"></div></div>' +
          '<div class="designer">' +
            '<div class="designer-palette" id="palette"></div>' +
            '<div class="designer-center">' +
              '<div class="designer-toolbar">' +
                '<div class="metric-list" id="pagebar"></div>' +
                '<div class="grow"></div>' +
                '<button class="btn sm" id="dz-save">保存页签</button>' +
                '<button class="btn sm soft" id="dz-screen">预览大屏</button>' +
                '<button class="btn sm primary" id="dz-publish">发布版本</button>' +
              '</div>' +
              '<div class="designer-stage" id="stage"></div>' +
            '</div>' +
            '<div class="designer-inspector" id="inspector"></div>' +
          '</div>';

        const back = document.createElement('button');
        back.className = 'btn';
        back.textContent = '← 返回看板列表';
        back.addEventListener('click', function () {
          window.location.hash = '#/dashboards';
        });
        container.querySelector('#dz-actions').appendChild(back);

        const stage = container.querySelector('#stage');
        Api.get('/datasets').then(function (list) {
          ctx.datasets = list.rows || [];
          paintPalette(ctx, stage);
          paintPageBar(ctx);
          const firstId = (ctx.page.widgets || []).map(function (widget) {
            return widget.query && widget.query.dataset_id;
          }).filter(Boolean)[0] || (ctx.datasets[0] ? ctx.datasets[0].id : 0);
          return firstId ? loadDatasetMeta(ctx, firstId) : null;
        }).then(function () {
          drawCanvas(ctx, stage);
          paintInspector(ctx);
        }).catch(function (err) {
          UI.error(stage, err.message);
        });

        container.querySelector('#dz-save').addEventListener('click', function () {
          savePage(ctx).then(function () {
            UI.toast('页签已保存', 'ok');
            reloadPage(ctx);
          }).catch(App.toastError);
        });
        container.querySelector('#dz-screen').addEventListener('click', function () {
          window.location.hash = '#/screen/' + ctx.dashboard.id + '/' + ctx.pageIndex;
        });
        container.querySelector('#dz-publish').addEventListener('click', function () {
          savePage(ctx).then(function () {
            return Api.post('/dashboards/' + ctx.dashboard.id + '/publish', { note: '设计器发布' });
          }).then(function (result) {
            UI.toast('已发布 V' + result.version, 'ok');
          }).catch(App.toastError);
        });
      }).catch(function (err) {
        UI.error(container, err.message);
      });
    }
  };
})();
