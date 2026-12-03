(function () {
  const registry = new Map();

  function dispose(target) {
    const chart = registry.get(target);
    if (chart) {
      chart.dispose();
      registry.delete(target);
    }
    target.innerHTML = '';
  }

  function kpiHtml(meta, dark) {
    const rate = meta.rate;
    let rateText = '';
    if (rate !== null && rate !== undefined) {
      const arrow = rate >= 0 ? '▲' : '▼';
      rateText = '<div class="r ' + (rate >= 0 ? '' : 'down') + '">' + arrow + ' ' + Math.abs(rate).toFixed(2) + '% 环比</div>';
    }
    if (dark) {
      return '<div class="board-kpi">' +
        '<div class="v">' + UI.esc(meta.text) + '<small>' + UI.esc(meta.unit || '') + '</small></div>' +
        '<div class="u">' + UI.esc(meta.name || '') + ' · 近 ' + (meta.points || 0) + ' 期</div>' +
        rateText +
        '</div>';
    }
    return '<div class="kpi">' +
      '<div class="k-label">' + UI.esc(meta.name || '') + '</div>' +
      '<div class="k-value">' + UI.esc(meta.text) + '<small>' + UI.esc(meta.unit || '') + '</small></div>' +
      '<div class="k-foot">' + (rateText ? rateText.replace('class="r', 'class="small') : '统计口径 · 近 ' + (meta.points || 0) + ' 期') + '</div>' +
      '</div>';
  }

  function tableHtml(meta, dark) {
    const columns = meta.columns || [];
    const rows = meta.rows || [];
    if (!rows.length) return '<div class="board-empty">暂无明细</div>';
    const head = columns.map(function (column) {
      return '<th class="' + (column.align === 'right' ? 'num' : '') + '">' + UI.esc(column.label) + '</th>';
    }).join('');
    const body = rows.map(function (row) {
      return '<tr>' + columns.map(function (column) {
        const value = row[column.key];
        return '<td class="' + (column.align === 'right' ? 'num' : '') + '">' + UI.esc(value === undefined || value === null ? '-' : value) + '</td>';
      }).join('') + '</tr>';
    }).join('');
    return '<div style="height:100%;overflow:auto"><table class="' + (dark ? 'board-table' : 'data') + '"><thead><tr>' + head + '</tr></thead><tbody>' + body + '</tbody></table></div>';
  }

  function compactAxes(option, target) {
    const height = target.clientHeight || 0;
    const width = target.clientWidth || 0;
    if (height >= 240 && width >= 420) return;
    const axisList = [];
    if (option.xAxis) axisList.push(option.xAxis);
    if (option.yAxis) axisList.push(option.yAxis);
    axisList.forEach(function (axis) {
      const items = Array.isArray(axis) ? axis : [axis];
      items.forEach(function (item) {
        if (!item) return;
        item.splitNumber = height < 240 ? 3 : 4;
        item.axisLabel = Object.assign({}, item.axisLabel, { fontSize: width < 420 ? 9 : 10 });
        if (item.type === 'category' && item.axisLabel && height < 240) {
          item.axisLabel.interval = 'auto';
          item.axisLabel.rotate = 0;
        }
      });
    });
    if (option.grid) {
      const grid = Array.isArray(option.grid) ? option.grid[0] : option.grid;
      if (grid) {
        grid.left = width < 420 ? 34 : 42;
        grid.right = 12;
      }
    }
  }

  function render(target, payload, options) {
    const opt = options || {};
    if (!target) return null;
    dispose(target);
    const meta = (payload && payload.meta) || {};
    const kind = meta.kind || (payload && payload.option && payload.option.kind) || 'empty';
    if (kind === 'empty') {
      target.innerHTML = '<div class="board-empty">' + UI.esc(meta.message || '暂无数据') + '</div>';
      return null;
    }
    if (kind === 'kpi') {
      target.innerHTML = kpiHtml(meta, opt.dark);
      return null;
    }
    if (kind === 'table') {
      target.innerHTML = tableHtml(meta, opt.dark);
      return null;
    }
    if (kind === 'text') {
      target.innerHTML = '<div class="board-text" style="text-align:' + UI.esc(meta.align || 'left') + '">' + UI.esc(meta.text || '') + '</div>';
      return null;
    }
    if (kind === 'divider') {
      target.innerHTML = '<div class="board-divider"><hr></div>';
      return null;
    }
    const chart = window.echarts.init(target, null, { renderer: 'canvas' });
    const option = JSON.parse(JSON.stringify(payload.option || {}));
    if (opt.hideTitle && option.title) {
      option.title.text = '';
      option.title.subtext = '';
    }
    if (opt.dark) {
      option.backgroundColor = 'transparent';
    }
    compactAxes(option, target);
    chart.setOption(option, true);
    registry.set(target, chart);
    if (typeof opt.onClick === 'function') {
      chart.on('click', function (params) {
        opt.onClick(params);
      });
    }
    return chart;
  }

  function resizeAll() {
    registry.forEach(function (chart, target) {
      if (!document.body.contains(target)) {
        chart.dispose();
        registry.delete(target);
        return;
      }
      chart.resize();
    });
  }

  function clearAll() {
    registry.forEach(function (chart) {
      chart.dispose();
    });
    registry.clear();
  }

  window.addEventListener('resize', UI.debounce(resizeAll, 180));

  window.Charts = {
    render: render,
    resizeAll: resizeAll,
    dispose: dispose,
    clearAll: clearAll
  };
})();
