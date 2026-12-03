(function () {
  const Views = window.Views || (window.Views = {});

  function periodOf() {
    const now = new Date();
    const pad = function (value) {
      return value < 10 ? '0' + value : String(value);
    };
    return now.getFullYear() + '-' + pad(now.getMonth() + 1);
  }

  function statusKind(status) {
    return status === 'risk' ? 'rose' : status === 'behind' ? 'amber' : status === 'ahead' ? 'teal' : 'brand';
  }

  function renderKpis(target, data) {
    const rows = data.rows || [];
    let sum = 0;
    let reached = 0;
    let risky = 0;
    let behind = 0;
    rows.forEach(function (row) {
      const rate = Number(row.rate) || 0;
      sum += rate;
      if (rate >= 100) reached += 1;
      if (row.status === 'risk') risky += 1;
      if (row.status === 'behind') behind += 1;
    });
    const average = rows.length ? Math.round((sum / rows.length) * 10) / 10 : 0;
    const cards = [
      { label: '本期目标', value: data.count || rows.length, unit: '项', foot: '期间 ' + (data.period || ''), tone: 'brand' },
      { label: '平均达成率', value: average, unit: '%', decimals: 1, foot: '已过 ' + (data.elapsed || 0) + ' / ' + (data.days || 0) + ' 天', tone: 'teal' },
      { label: '达标项', value: reached, unit: '项', foot: '达成率已达 100%', tone: 'teal' },
      { label: '风险项', value: risky, unit: '项', foot: '滞后 ' + behind + ' 项', tone: risky ? 'rose' : 'amber' }
    ];
    target.innerHTML = '<div class="grid cols-4">' + cards.map(function (card) {
      return '<div class="kpi tone-' + card.tone + '">' +
        '<div class="k-label">' + card.label + '</div>' +
        '<div class="k-value">' + UI.num(card.value, card.decimals || 0) + '<small>' + card.unit + '</small></div>' +
        '<div class="k-foot">' + UI.esc(card.foot) + '</div></div>';
    }).join('') + '</div>';
  }

  function renderRows(target, rows) {
    const columns = [
      { key: 'name', label: '指标', render: function (row) {
          return '<div><b>' + UI.esc(row.name) + '</b><div class="small muted">' + UI.esc(row.dataset || '') +
            (row.owner ? ' · 负责人 ' + UI.esc(row.owner) : '') + '</div></div>';
      } },
      { key: 'target', label: '目标值', render: function (row) { return UI.num(row.target, 0) + (row.unit || ''); } },
      { key: 'actual', label: '当前值', render: function (row) { return UI.num(row.actual, 0); } },
      { key: 'rate', label: '达成率', render: function (row) {
          const width = Math.max(2, Math.min(100, row.rate || 0));
          return '<div class="bar-track"><div class="bar-fill" style="width:' + width + '%"></div></div>' +
            '<div class="small muted">' + UI.num(row.rate, 1) + '% · 节奏 ' + UI.num(row.pace, 0) + '%</div>';
      } },
      { key: 'forecast', label: '月底预测', render: function (row) { return UI.num(row.forecast, 0); } },
      { key: 'gap', label: '缺口', render: function (row) { return row.gap ? UI.num(row.gap, 0) : '-'; } },
      { key: 'status_text', label: '状态', render: function (row) {
          return UI.tag(row.status_text, statusKind(row.status));
      } },
      { key: 'suggestion', label: '建议', render: function (row) { return '<span class="small">' + UI.esc(row.suggestion || '') + '</span>'; } },
      { key: 'op', label: '操作', render: function (row) {
          return '<button class="btn mini" data-target-code="' + UI.esc(row.code) + '">调整</button>';
      } }
    ];
    target.innerHTML = UI.table(columns, rows, { empty: '本期尚未设置目标，可先采纳系统建议值' });
    target.querySelectorAll('[data-target-code]').forEach(function (button) {
      button.addEventListener('click', function () {
        const code = button.getAttribute('data-target-code');
        const row = rows.find(function (item) {
          return item.code === code;
        });
        if (row) openEditor(row, function () { window.dispatchEvent(new CustomEvent('targets:reload')); });
      });
    });
  }

  function openEditor(row, done) {
    UI.layer(
      UI.field('指标', '<input class="input" value="' + UI.esc(row.name) + '" disabled>') +
      UI.field('目标值（' + UI.esc(row.unit || '数值') + '）', UI.input('target', String(row.target || ''), 'type="number" min="0"')) +
      UI.field('负责人', UI.input('owner', row.owner || '', 'placeholder="例如 王佳驿"')) +
      UI.field('考核方向', '<select class="input" name="direction">' +
        '<option value="up"' + (row.direction === 'down' ? '' : ' selected') + '>越高越好</option>' +
        '<option value="down"' + (row.direction === 'down' ? ' selected' : '') + '>越低越好</option></select>') +
      UI.field('备注', UI.input('note', row.note || '', 'placeholder="目标口径说明，可留空"')),
      {
        title: '调整目标 · ' + row.name,
        size: 'narrow',
        footer: [
          { label: '取消', onClick: function (ctx) { ctx.close(); } },
          { label: '保存', kind: 'primary', onClick: function (ctx) {
              const form = UI.readForm(ctx.body);
              if (!form.target || Number(form.target) <= 0) {
                UI.toast('请填写大于 0 的目标值', 'err');
                return;
              }
              Api.post('/targets', {
                period: row.period,
                metric_code: row.code,
                target: Number(form.target),
                owner: form.owner,
                direction: form.direction,
                note: form.note
              }).then(function () {
                UI.toast('目标已更新', 'ok');
                ctx.close();
                if (done) done();
              }).catch(function (err) {
                UI.toast(err.message, 'err');
              });
            } }
        ]
      }
    );
  }

  function openSuggest(period) {
    Api.get('/targets/suggest', { period: period }).then(function (data) {
      const rows = data.rows || [];
      if (!rows.length) {
        UI.toast('暂无可参考的历史区间', 'err');
        return;
      }
      const body = UI.table([
        { key: 'metric_name', label: '指标' },
        { key: 'dataset', label: '所属数据域' },
        { key: 'base_value', label: '上月实际', render: function (row) { return UI.num(row.base_value, 0) + (row.unit || ''); } },
        { key: 'suggest', label: '建议目标', render: function (row) { return UI.num(row.suggest, 0); } },
        { key: 'reason', label: '测算依据' }
      ], rows);
      UI.layer(body, {
        title: '按上月实际生成建议目标',
        size: 'wide',
        footer: [
          { label: '取消', onClick: function (ctx) { ctx.close(); } },
          { label: '全部采纳', kind: 'primary', onClick: function (ctx) {
              Api.post('/targets/adopt', { period: period }).then(function (result) {
                UI.toast('已写入 ' + result.count + ' 项目标', 'ok');
                ctx.close();
                window.dispatchEvent(new CustomEvent('targets:reload'));
              }).catch(function (err) {
                UI.toast(err.message, 'err');
              });
            } }
        ]
      });
    }).catch(function (err) {
      UI.toast(err.message, 'err');
    });
  }

  Views.targets = {
    title: '目标管理',
    sub: '按月设定经营目标，自动测算达成率、月底预测与缺口',
    render: function (container) {
      const period = periodOf();
      container.innerHTML =
        '<div class="page-head"><div><h2>目标管理</h2>' +
          '<p>目标值与每日实际对比，自动给出完成风险与追赶建议</p></div>' +
          '<div class="grow"></div><div class="btn-row" id="tg-actions"></div></div>' +
        '<div class="stack">' +
          '<div id="tg-kpis"></div>' +
          '<div class="card"><div class="card-head"><h3>本期目标进度</h3>' +
            '<span class="sub" id="tg-text"></span><div class="grow"></div>' +
            '<input class="input" id="tg-period" type="month" value="' + period + '" style="width:150px"></div>' +
            '<div class="card-body tight" id="tg-rows"></div></div>' +
        '</div>';

      const actions = container.querySelector('#tg-actions');
      const refresh = document.createElement('button');
      refresh.className = 'btn';
      refresh.textContent = '刷新';
      refresh.addEventListener('click', function () {
        load(container);
      });
      const suggest = document.createElement('button');
      suggest.className = 'btn primary';
      suggest.textContent = '生成建议目标';
      suggest.addEventListener('click', function () {
        openSuggest(container.querySelector('#tg-period').value || period);
      });
      actions.appendChild(refresh);
      actions.appendChild(suggest);

      container.querySelector('#tg-period').addEventListener('change', function () {
        load(container);
      });

      window.addEventListener('targets:reload', function () {
        load(container);
      });
      load(container);
    }
  };

  function load(container) {
    const period = container.querySelector('#tg-period').value || periodOf();
    UI.loading(container.querySelector('#tg-rows'), '正在核算目标进度');
    Api.get('/targets/progress', { period: period }).then(function (data) {
      renderKpis(container.querySelector('#tg-kpis'), data);
      renderRows(container.querySelector('#tg-rows'), data.rows || []);
      container.querySelector('#tg-text').textContent = data.text || '';
    }).catch(function (err) {
      UI.error(container.querySelector('#tg-rows'), err.message);
    });
  }
})();
