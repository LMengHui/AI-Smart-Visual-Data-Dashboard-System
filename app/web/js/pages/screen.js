(function () {
  const Views = window.Views || (window.Views = {});

  function loadPayload(options, pageIndex) {
    if (options.token) return Api.get('/share/' + options.token, { page: pageIndex });
    return Api.get('/dashboards/' + options.id + '/screen', { page: pageIndex });
  }

  function detailDialog(item, path) {
    const query = (item.widget || {}).query || {};
    UI.layer('<div id="detail-holder" class="small muted">正在读取明细…</div>', {
      title: '数据明细 · ' + (item.widget || {}).title,
      size: 'wide'
    });
    const holder = document.getElementById('detail-holder');
    Api.post('/query/detail', {
      dataset_id: query.dataset_id,
      path: path || [],
      limit: 50
    }).then(function (data) {
      const columns = (data.columns || []).slice(0, 12).map(function (column) {
        return {
          key: column.field,
          label: column.label,
          align: column.data_type === 'number' ? 'right' : 'left',
          render: function (row) {
            const value = row[column.field];
            if (typeof value === 'number') return UI.num(value, column.data_type === 'number' ? 2 : 0);
            return UI.esc(value === null || value === undefined ? '-' : value);
          }
        };
      });
      holder.innerHTML = '<div class="small muted mb-8">共 ' + UI.num(data.total || 0, 0) + ' 行，显示前 50 行</div>' +
        UI.table(columns, data.rows || [], { empty: '没有匹配的明细数据' });
    }).catch(function (err) {
      UI.error(holder, err.message);
    });
  }

  function renderBoard(ctx, container) {
    const payload = ctx.payload;
    const canvas = payload.page.canvas || {};
    const rowH = Number(canvas.row_height || 24);
    const widgets = payload.widgets || [];
    const maxY = widgets.reduce(function (peak, item) {
      const widget = item.widget || {};
      return Math.max(peak, (widget.y || 0) + (widget.h || 6));
    }, 10);
    const board = container.querySelector('#board-canvas');
    const width = board.clientWidth || 1200;
    const cellW = width / 12;
    board.style.height = (maxY * rowH + 20) + 'px';
    board.innerHTML = widgets.map(function (item, index) {
      const widget = item.widget || {};
      const left = (widget.x || 0) * cellW + 6;
      const top = (widget.y || 0) * rowH + 6;
      const w = (widget.w || 6) * cellW - 12;
      const h = (widget.h || 6) * rowH - 12;
      if (widget.type === 'divider') {
        return '<div class="board-cell" data-cell="' + index + '" style="left:' + left + 'px;top:' + top +
          'px;width:' + w + 'px;height:' + h + 'px;background:transparent;border:0;box-shadow:none">' +
          '<div class="board-divider"><hr></div></div>';
      }
      if (widget.type === 'text') {
        return '<div class="board-cell" data-cell="' + index + '" style="left:' + left + 'px;top:' + top +
          'px;width:' + w + 'px;height:' + h + 'px;background:transparent;border-color:transparent;box-shadow:none">' +
          '<div class="board-text">' + UI.esc((widget.options || {}).content || '') + '</div></div>';
      }
      return '<div class="board-cell" data-cell="' + index + '" style="left:' + left + 'px;top:' + top +
        'px;width:' + w + 'px;height:' + h + 'px">' +
        '<div class="cell-title"><span class="grow">' + UI.esc(widget.title) + '</span>' +
          (item.cost_ms !== undefined ? '<span style="color:#5f7fa8;font-size:10.5px">' + item.cost_ms + ' ms</span>' : '') +
        '</div><div class="cell-body"><div></div></div></div>';
    }).join('');
    widgets.forEach(function (item, index) {
      const cell = board.querySelector('[data-cell="' + index + '"]');
      if (!cell) return;
      const holder = cell.querySelector('.cell-body > div');
      if (!holder) return;
      const widget = item.widget || {};
      const onClick = function (params) {
        const query = widget.query || {};
        const dimensions = query.dimensions || [];
        if (!dimensions.length || !params.name) return;
        drill(ctx, item, dimensions[0], params.name, container);
      };
      Charts.render(holder, item, { dark: true, hideTitle: true, onClick: onClick });
    });
    const footer = container.querySelector('#board-foot');
    if (footer) {
      footer.innerHTML = '<span>数据生成时间 ' + UI.esc(payload.generated_at) + '</span>' +
        '<span>组件 ' + widgets.length + ' 个</span>' +
        '<span>刷新间隔 ' + ((payload.page.canvas || {}).refresh_seconds || 0) + ' 秒</span>' +
        (payload.errors && payload.errors.length ? '<span style="color:#ffb4b4">异常组件 ' + payload.errors.length + ' 个</span>' : '');
    }
  }

  function drill(ctx, item, field, value, container) {
    const widget = item.widget || {};
    const path = ctx.paths[widget.id] || [];
    const dialog = UI.layer(
      '<div class="small muted mb-8">正在按「' + UI.esc(field) + ' = ' + UI.esc(value) + '」下钻</div><div id="drill-holder"></div>',
      { title: '下钻 · ' + widget.title, size: 'wide' }
    );
    const holder = dialog.body.querySelector('#drill-holder');
    Api.post('/query/drill', { widget: widget, field: field, value: value, path: path }).then(function (data) {
      ctx.paths[widget.id] = [];
      data.path.forEach(function (step) {
        if (step.field && step.value !== undefined) {
          ctx.paths[widget.id].push({ field: step.field, value: step.value });
        }
      });
      const crumbs = (data.path || []).map(function (step) {
        return '<span class="step">' + UI.esc(step.label || step.value) + '</span>';
      }).join('<span class="sep">›</span>');
      holder.innerHTML = '<div class="crumb mb-12">' + (crumbs || '<span class="muted">全部数据</span>') + '</div>' +
        '<div id="drill-chart" style="height:300px;background:#0e1b2e;border-radius:10px;padding:6px"></div>' +
        '<div class="row mt-12"><span class="small muted">' +
          (data.next ? '下一层：' + UI.esc(data.next.name || data.next.field) : '已到最细粒度') +
        '</span><div class="grow"></div><button class="btn sm" id="drill-detail">查看明细</button></div>';
      Charts.render(holder.querySelector('#drill-chart'), data, { hideTitle: true, onClick: function (params) {
        const nextField = (data.next && data.next.field) || field;
        if (params.name) drill(ctx, item, nextField, params.name, container);
      } });
      holder.querySelector('#drill-detail').addEventListener('click', function () {
        detailDialog(item, ctx.paths[widget.id] || []);
      });
    }).catch(function (err) {
      UI.error(holder, err.message);
    });
  }

  Views.screen = {
    title: '数据大屏',
    sub: '',
    render: function (container, options) {
      const ctx = { payload: null, paths: {}, pageIndex: options.page || 0 };
      container.innerHTML = '<div class="empty" style="color:#7f9bc4">正在装载大屏数据…</div>';
      loadPayload(options, ctx.pageIndex).then(function (payload) {
        ctx.payload = payload;
        const dashboard = payload.dashboard || {};
        const pages = payload.pages || [];
        const shareMode = !!options.token;
        container.innerHTML =
          '<div class="board-wrap">' +
            '<div class="board-head">' +
              (shareMode ? '' : '<button class="btn sm ghost" id="sc-back" style="color:#9fc2ee">← 返回</button>') +
              '<div><h2>' + UI.esc(dashboard.name) + '</h2>' +
                '<div class="sub">' + UI.esc((payload.page || {}).name || '') + ' · 实时取数</div></div>' +
              '<div class="grow"></div>' +
              '<div class="metric-list" id="sc-pages">' + pages.map(function (page) {
                return '<span class="metric-chip' + (page.index === ctx.pageIndex ? ' on' : '') + '" data-page="' + page.index + '">' +
                  UI.esc(page.name) + '</span>';
              }).join('') + '</div>' +
              '<button class="btn sm" id="sc-refresh" style="margin-left:10px">刷新</button>' +
              '<button class="btn sm" id="sc-full">全屏</button>' +
            '</div>' +
            '<div class="board-canvas" id="board-canvas"></div>' +
            '<div class="board-foot" id="board-foot"></div>' +
          '</div>';
        if (!shareMode) {
          container.querySelector('#sc-back').addEventListener('click', function () {
            window.location.hash = '#/dashboards';
          });
        }
        container.querySelector('#sc-refresh').addEventListener('click', function () {
          Views.screen.render(container, options);
        });
        container.querySelector('#sc-full').addEventListener('click', function () {
          const target = container.querySelector('.board-wrap');
          if (target.requestFullscreen) target.requestFullscreen();
        });
        container.querySelectorAll('[data-page]').forEach(function (chip) {
          chip.addEventListener('click', function () {
            Views.screen.render(container, Object.assign({}, options, { page: Number(chip.getAttribute('data-page')) }));
          });
        });
        renderBoard(ctx, container);
      }).catch(function (err) {
        UI.error(container, err.message);
      });
    }
  };
})();
