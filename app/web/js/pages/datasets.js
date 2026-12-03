(function () {
  const Views = window.Views || (window.Views = {});
  const GROUP_MAP = { media: '媒体投放', business: '商务合作', promotion: '推广拉新', compute: '算力资源' };
  const TYPE_MAP = { number: '数值', date: '日期', text: '文本', bool: '布尔' };

  function groupName(code) {
    return GROUP_MAP[code] || code || '-';
  }

  function openFieldDialog(dataset, field, reload) {
    const dialog = UI.layer(
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('字段名', '<input class="input" value="' + UI.esc(field.field) + '" disabled>') +
        UI.field('显示名称', UI.input('label', field.label || field.field)) +
      '</div>' +
      UI.field('字段类型', UI.select('data_type', [
        { value: 'number', label: '数值' },
        { value: 'text', label: '文本' },
        { value: 'date', label: '日期' },
        { value: 'bool', label: '布尔' }
      ], field.data_type)) +
      '<div class="field-row" style="margin-bottom:12px">' +
        '<label class="row"><input type="checkbox" name="is_dim" ' + (field.is_dim ? 'checked' : '') + '> 可作为维度</label>' +
        '<label class="row"><input type="checkbox" name="is_metric" ' + (field.is_metric ? 'checked' : '') + '> 可作为度量</label>' +
      '</div>' +
      UI.field('口径说明', '<textarea class="textarea" name="note" rows="3" placeholder="例如：媒体账户实际扣费，含返点前金额">' + UI.esc(field.sample || '') + '</textarea>', '口径说明会写进数据集字段字典，便于多人协作时对齐认知'),
      {
        title: '调整字段口径 · ' + (field.label || field.field),
        footer: [
          { label: '取消', onClick: function (ctx) { ctx.close(); } },
          { label: '保存', kind: 'primary', onClick: function (ctx) {
              const form = UI.readForm(ctx.body);
              Api.put('/datasets/' + dataset.id + '/fields/' + encodeURIComponent(field.field), {
                label: form.label,
                data_type: form.data_type,
                is_dim: form.is_dim ? 1 : 0,
                is_metric: form.is_metric ? 1 : 0,
                sample: form.note
              }).then(function () {
                UI.toast('字段口径已更新', 'ok');
                ctx.close();
                reload();
              }).catch(App.toastError);
            } }
        ]
      }
    );
    return dialog;
  }

  function openDatasetDrawer(dataset) {
    const drawer = UI.drawer({
      title: dataset.name + ' · ' + groupName(dataset.group_code),
      body: '<div class="tabs" id="ds-tabs">' +
          '<div class="tab active" data-tab="fields">字段口径</div>' +
          '<div class="tab" data-tab="rows">数据预览</div>' +
          '<div class="tab" data-tab="dims">维度定义</div>' +
        '</div><div id="ds-pane"></div>'
    });
    const pane = drawer.body.querySelector('#ds-pane');
    const loadFields = function () {
      UI.loading(pane, '正在读取字段字典');
      Api.get('/datasets/' + dataset.id + '/fields').then(function (data) {
        const columns = [
          { key: 'field', label: '字段', render: function (row) { return '<span class="mono">' + UI.esc(row.field) + '</span>'; } },
          { key: 'label', label: '显示名' },
          { key: 'data_type', label: '类型', render: function (row) { return UI.tag(TYPE_MAP[row.data_type] || row.data_type, 'grey'); } },
          { key: 'role', label: '角色', render: function (row) {
              const parts = [];
              if (row.is_dim) parts.push(UI.tag('维度', 'brand'));
              if (row.is_metric) parts.push(UI.tag('度量', 'teal'));
              return parts.join(' ') || '-';
            } },
          { key: 'sample', label: '样例值', render: function (row) { return '<span class="muted">' + UI.esc((row.sample || '').slice(0, 28) || '-') + '</span>'; } },
          { key: 'op', label: '操作', render: function (row) {
              return '<span class="op" data-field="' + UI.esc(row.field) + '">调整口径</span>';
            } }
        ];
        pane.innerHTML = UI.table(columns, data.rows || [], { empty: '暂无字段' });
        pane.querySelectorAll('[data-field]').forEach(function (element) {
          element.addEventListener('click', function () {
            const row = (data.rows || []).find(function (item) {
              return item.field === element.getAttribute('data-field');
            });
            openFieldDialog(dataset, row, loadFields);
          });
        });
      }).catch(function (err) {
        UI.error(pane, err.message);
      });
    };
    const loadRows = function (offset) {
      UI.loading(pane, '正在读取数据行');
      Api.get('/datasets/' + dataset.id + '/preview', { limit: 20, offset: offset || 0 }).then(function (data) {
        const columns = (data.columns || []).map(function (name) {
          return {
            key: name,
            label: name,
            render: function (row) {
              const value = row[name];
              return '<span class="' + (typeof value === 'number' ? 'mono' : '') + '">' + UI.esc(value === null || value === undefined ? '-' : value) + '</span>';
            }
          };
        });
        pane.innerHTML = '<div class="row mb-8"><span class="small muted">共 ' + UI.num(data.total, 0) +
          ' 行，当前显示第 ' + ((offset || 0) + 1) + ' 至 ' + Math.min((offset || 0) + 20, data.total) + ' 行</span></div>' +
          UI.table(columns, data.rows || [], { empty: '暂无数据行' }) +
          '<div class="pager"><button class="btn sm" id="pg-prev" ' + ((offset || 0) <= 0 ? 'disabled' : '') + '>上一页</button>' +
          '<button class="btn sm" id="pg-next" ' + ((offset || 0) + 20 >= data.total ? 'disabled' : '') + '>下一页</button></div>';
        const prev = pane.querySelector('#pg-prev');
        const next = pane.querySelector('#pg-next');
        if (prev) prev.addEventListener('click', function () { loadRows(Math.max(0, (offset || 0) - 20)); });
        if (next) next.addEventListener('click', function () { loadRows((offset || 0) + 20); });
      }).catch(function (err) {
        UI.error(pane, err.message);
      });
    };
    const loadDims = function () {
      UI.loading(pane, '正在读取维度');
      Api.get('/dimensions', { dataset_id: dataset.id }).then(function (data) {
        const columns = [
          { key: 'name', label: '维度名称' },
          { key: 'code', label: '编码', render: function (row) { return '<span class="mono">' + UI.esc(row.code) + '</span>'; } },
          { key: 'field', label: '绑定字段', render: function (row) { return '<span class="mono">' + UI.esc(row.field) + '</span>'; } },
          { key: 'level_index', label: '层级', align: 'right' },
          { key: 'description', label: '说明', render: function (row) { return '<span class="muted">' + UI.esc(row.description || '-') + '</span>'; } }
        ];
        pane.innerHTML = UI.table(columns, data.rows || [], { empty: '该数据集尚未定义层级维度' }) +
          '<div class="small muted mt-8">层级维度用于数据下钻：层级数字越小越靠外，例如 1 渠道、2 计划、3 创意。</div>';
      }).catch(function (err) {
        UI.error(pane, err.message);
      });
    };
    drawer.body.querySelectorAll('.tab').forEach(function (tab) {
      tab.addEventListener('click', function () {
        drawer.body.querySelectorAll('.tab').forEach(function (item) {
          item.classList.remove('active');
        });
        tab.classList.add('active');
        const name = tab.getAttribute('data-tab');
        if (name === 'fields') loadFields();
        else if (name === 'rows') loadRows(0);
        else loadDims();
      });
    });
    loadFields();
    return drawer;
  }

  function openQuality(dataset) {
    const drawer = UI.drawer({
      title: dataset.name + ' · 质量体检',
      body: '<div class="stack"><div id="qa-score"></div><div id="qa-summary" class="small muted"></div><div id="qa-issues"></div></div>'
    });
    const scoreHolder = drawer.body.querySelector('#qa-score');
    const summaryHolder = drawer.body.querySelector('#qa-summary');
    const issuesHolder = drawer.body.querySelector('#qa-issues');
    UI.loading(issuesHolder, '正在扫描字段分布');
    Api.get('/datasets/' + dataset.id + '/quality').then(function (data) {
      scoreHolder.innerHTML = '<div class="kpi tone-' + (data.score >= 90 ? 'teal' : data.score >= 75 ? 'brand' : 'rose') + '">' +
        '<div class="k-label">质量评分</div><div class="k-value">' + UI.num(data.score, 0) + '<small>分</small></div>' +
        '<div class="k-foot">' + UI.esc(data.grade) + ' · 严重 ' + data.critical + ' 项 · 提示 ' + data.warn + ' 项</div></div>';
      summaryHolder.textContent = data.summary || ('共 ' + UI.num(data.rows, 0) + ' 条记录、' + data.fields + ' 个字段');
      const issues = data.issues || [];
      issuesHolder.innerHTML = issues.length
        ? issues.map(function (item) {
            const kind = item.level === 'critical' ? 'rose' : item.level === 'warn' ? 'amber' : 'brand';
            const label = item.level === 'critical' ? '严重' : item.level === 'warn' ? '提示' : '关注';
            return '<div class="issue-item"><div class="ii-head">' + UI.tag(label, kind) + '<b>' + UI.esc(item.title) + '</b></div>' +
              '<div class="ii-text">' + UI.esc(item.detail) + '</div>' +
              '<div class="ii-suggest">建议：' + UI.esc(item.suggest) + '</div></div>';
          }).join('')
        : '<div class="empty">字段空值、取值分布与类型均正常</div>';
    }).catch(function (err) {
      UI.error(issuesHolder, err.message);
    });
    return drawer;
  }

  function openClean(dataset, reload) {
    let rules = [];
    const dialog = UI.layer('<div class="stack"><div class="small muted" id="cl-text">正在分析可清洗项</div><div id="cl-list"></div></div>', {
      title: dataset.name + ' · 数据清洗',
      size: 'wide',
      footer: [
        { label: '取消', onClick: function (ctx) { ctx.close(); } },
        { label: '执行清洗', kind: 'primary', onClick: function (ctx) {
            const picked = rules.filter(function (item) {
              return item.checked !== false;
            });
            Api.post('/datasets/' + dataset.id + '/clean', { rules: picked }).then(function (result) {
              UI.toast('清洗完成，处理 ' + UI.num(result.total, 0) + ' 处，备份表 ' + result.backup, 'ok');
              ctx.close();
              if (reload) reload();
            }).catch(function (err) {
              UI.toast(err.message, 'err');
            });
          } }
      ]
    });
    const listHolder = dialog.body.querySelector('#cl-list');
    const textHolder = dialog.body.querySelector('#cl-text');
    Api.get('/datasets/' + dataset.id + '/clean').then(function (data) {
      rules = data.rules || [];
      textHolder.textContent = data.text || '';
      if (!rules.length) {
        listHolder.innerHTML = '<div class="empty">没有需要清洗的项目</div>';
        return;
      }
      listHolder.innerHTML = rules.map(function (item, index) {
        return '<label class="clean-row"><input type="checkbox" data-idx="' + index + '" checked>' +
          '<div><b>' + UI.esc(item.title) + '</b><div class="small muted">' + UI.esc(item.detail) + '</div></div>' +
          '<span class="tag grey">' + (item.affected || 0) + ' 条</span></label>';
      }).join('');
      listHolder.querySelectorAll('[data-idx]').forEach(function (box) {
        box.addEventListener('change', function () {
          rules[Number(box.getAttribute('data-idx'))].checked = box.checked;
        });
      });
    }).catch(function (err) {
      UI.error(listHolder, err.message);
    });
    return dialog;
  }

  function openImportDialog(done) {
    const groups = ((App.state.meta || {}).groups || []).map(function (item) {
      return { value: item.code, label: item.name };
    });
    const dialog = UI.layer(
      '<div class="field"><label>数据文件</label>' +
        '<input type="file" id="imp-file" accept=".csv,.xlsx,.xls" style="font-size:12px">' +
        '<span class="hint">支持 CSV 与 Excel（xlsx），首行作为字段名，单文件不超过 32 MB</span></div>' +
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('数据源名称', UI.input('name', '', 'placeholder="例如：媒体投放日报"')) +
        UI.field('数据集名称', UI.input('dataset_name', '', 'placeholder="例如：媒体投放日报表"')) +
      '</div>' +
      '<div class="grid cols-2" style="gap:12px">' +
        UI.field('业务域', UI.select('group_code', groups, groups.length ? groups[0].value : 'media')) +
        UI.field('刷新方式', UI.select('refresh_mode', [
          { value: 'replace', label: '整表替换' },
          { value: 'append', label: '追加写入' }
        ], 'replace')) +
      '</div>' +
      '<div id="imp-sample" class="small muted">选择文件后可预览前 20 行，确认字段识别是否正常。</div>',
      {
        title: '导入数据文件',
        size: 'wide',
        footer: [
          { label: '取消', onClick: function (ctx) { ctx.close(); } },
          { label: '开始导入', kind: 'primary', onClick: function (ctx) {
              const input = ctx.body.querySelector('#imp-file');
              if (!input.files || !input.files[0]) {
                UI.toast('请先选择数据文件', 'err');
                return;
              }
              const form = UI.readForm(ctx.body);
              const payload = new FormData();
              payload.append('file', input.files[0]);
              payload.append('name', form.name || input.files[0].name);
              payload.append('dataset_name', form.dataset_name || form.name || input.files[0].name);
              payload.append('group_code', form.group_code);
              payload.append('refresh_mode', form.refresh_mode);
              const button = ctx.button;
              button.disabled = true;
              button.textContent = '正在导入…';
              Api.upload('/datasets/import', payload).then(function (result) {
                UI.toast('导入完成，写入 ' + UI.num(result.row_count, 0) + ' 行', 'ok');
                ctx.close();
                done();
              }).catch(function (err) {
                UI.toast(err.message, 'err');
                button.disabled = false;
                button.textContent = '开始导入';
              });
            } }
        ]
      }
    );
    dialog.body.querySelector('#imp-file').addEventListener('change', function (event) {
      const file = event.target.files[0];
      const holder = dialog.body.querySelector('#imp-sample');
      if (!file) return;
      holder.innerHTML = '正在解析文件…';
      const payload = new FormData();
      payload.append('file', file);
      Api.upload('/datasets/preview', payload).then(function (data) {
        const head = (data.header || []).map(function (name) {
          return '<th>' + UI.esc(name) + '</th>';
        }).join('');
        const body = (data.rows || []).slice(0, 5).map(function (row) {
          return '<tr>' + (data.header || []).map(function (name) {
            return '<td>' + UI.esc(row[name] === undefined || row[name] === null ? '' : row[name]) + '</td>';
          }).join('') + '</tr>';
        }).join('');
        holder.innerHTML = '<div class="small muted mb-8">识别到 ' + (data.header || []).length + ' 个字段、共 ' +
          UI.num(data.total, 0) + ' 行数据，以下为前 5 行：</div>' +
          '<div class="table-wrap" style="max-height:200px"><table class="data"><thead><tr>' + head + '</tr></thead><tbody>' + body + '</tbody></table></div>';
      }).catch(function (err) {
        holder.innerHTML = '<span style="color:#e5484d">' + UI.esc(err.message) + '</span>';
      });
    });
    return dialog;
  }

  Views.datasets = {
    title: '数据接入',
    sub: '上传业务表格、维护字段口径与层级维度',
    render: function (container) {
      const groups = ((App.state.meta || {}).groups || []);
      container.innerHTML =
        '<div class="page-head"><div><h2>数据接入</h2>' +
          '<p>按业务域管理数据集，导入后可直接用于指标与看板</p></div><div class="grow"></div>' +
          '<div class="btn-row" id="ds-actions"></div></div>' +
        '<div class="filter-bar">' +
          '<div class="search">⌕<input id="ds-keyword" placeholder="搜索数据集名称或编码"></div>' +
          '<select class="select" id="ds-group"><option value="">全部业务域</option>' +
            groups.map(function (item) { return '<option value="' + item.code + '">' + item.name + '</option>'; }).join('') +
          '</select>' +
          '<select class="select" id="ds-status"><option value="">全部状态</option>' +
            '<option value="1">启用</option><option value="0">停用</option></select>' +
          '<div class="grow"></div><span class="small muted" id="ds-count"></span>' +
        '</div>' +
        '<div class="card"><div class="card-body tight" id="ds-table"></div></div>' +
        '<div class="grid cols-2 mt-16">' +
          '<div class="card"><div class="card-head"><h3>数据源</h3><span class="sub">原始文件落库记录</span></div>' +
            '<div class="card-body tight" id="ds-sources"></div></div>' +
          '<div class="card"><div class="card-head"><h3>接入说明</h3></div>' +
            '<div class="card-body small muted" style="line-height:2">' +
              '<div>1. 首行必须是字段名，日期列建议使用 <span class="mono">YYYY-MM-DD</span> 格式。</div>' +
              '<div>2. 导入时系统会按样例值推断字段类型，可在字段口径里手工修正。</div>' +
              '<div>3. 同名数据集再次导入选择“整表替换”即可完成日常刷新。</div>' +
              '<div>4. 字段一旦被指标引用，修改类型前请先在指标中心确认口径。</div>' +
            '</div></div>' +
        '</div>';

      const tableHolder = container.querySelector('#ds-table');
      const countHolder = container.querySelector('#ds-count');
      const actionHolder = container.querySelector('#ds-actions');
      const keyword = container.querySelector('#ds-keyword');
      const groupSelect = container.querySelector('#ds-group');
      const statusSelect = container.querySelector('#ds-status');

      if (App.can('dataset.manage')) {
        const button = document.createElement('button');
        button.className = 'btn primary';
        button.textContent = '＋ 导入数据文件';
        button.addEventListener('click', function () {
          openImportDialog(load);
        });
        actionHolder.appendChild(button);
      }

      const load = function () {
        UI.loading(tableHolder, '正在读取数据集');
        Api.get('/datasets', {
          keyword: keyword.value.trim(),
          group: groupSelect.value,
          status: statusSelect.value
        }).then(function (data) {
          const rows = data.rows || [];
          countHolder.textContent = '共 ' + rows.length + ' 个数据集';
          const columns = [
            { key: 'name', label: '数据集', render: function (row) {
                return '<div style="font-weight:500">' + UI.esc(row.name) + '</div>' +
                  '<div class="small muted mono">' + UI.esc(row.code) + '</div>';
              } },
            { key: 'group_code', label: '业务域', render: function (row) { return UI.tag(groupName(row.group_code), 'brand'); } },
            { key: 'row_count', label: '记录数', align: 'right', render: function (row) { return UI.num(row.row_count, 0); } },
            { key: 'field_count', label: '字段', align: 'right' },
            { key: 'metric_count', label: '指标', align: 'right' },
            { key: 'file_name', label: '来源文件', render: function (row) {
                return '<span class="muted">' + UI.esc(row.file_name || '-') + '</span>';
              } },
            { key: 'updated_at', label: '更新时间', render: function (row) { return UI.esc(UI.time(row.updated_at)); } },
            { key: 'op', label: '操作', render: function (row) {
                const parts = ['<span class="op" data-act="view" data-id="' + row.id + '">查看</span>'];
                if (App.can('metric.view')) parts.push('<span class="op" data-act="metrics" data-id="' + row.id + '">指标</span>');
                parts.push('<span class="op" data-act="quality" data-id="' + row.id + '">体检</span>');
                if (App.can('dataset.manage')) parts.push('<span class="op" data-act="clean" data-id="' + row.id + '">清洗</span>');
                if (App.can('dataset.manage')) parts.push('<span class="op danger" data-act="del" data-id="' + row.id + '">删除</span>');
                return parts.join('');
              } }
          ];
          tableHolder.innerHTML = UI.table(columns, rows, { empty: '还没有接入数据集，先导入一份业务表格' });
          tableHolder.querySelectorAll('[data-act]').forEach(function (element) {
            element.addEventListener('click', function () {
              const id = Number(element.getAttribute('data-id'));
              const row = rows.find(function (item) { return item.id === id; });
              const act = element.getAttribute('data-act');
              if (act === 'view') openDatasetDrawer(row);
              else if (act === 'quality') openQuality(row);
              else if (act === 'clean') openClean(row, load);
              else if (act === 'metrics') {
                Api.get('/metrics/options/' + id).then(function (options) {
                  const list = (options.metrics || []).map(function (item) {
                    return UI.tag(item.name + ' · ' + item.code, item.metric_type === 'derived' ? 'violet' : 'teal');
                  }).join(' ');
                  UI.layer('<div class="stack"><div class="small muted">数据集 ' + UI.esc(row.name) + ' 已定义 ' +
                    (options.metrics || []).length + ' 个指标</div><div class="metric-list">' + (list || '暂无指标') + '</div></div>',
                    { title: '数据集指标', size: 'wide' });
                }).catch(App.toastError);
              } else if (act === 'del') {
                UI.confirm('删除数据集「' + row.name + '」后，其字段与指标定义一并移除，且不可恢复。', { danger: true }).then(function (ok) {
                  if (!ok) return;
                  Api.del('/datasets/' + id).then(function () {
                    UI.toast('数据集已删除', 'ok');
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

      const loadSources = function () {
        const holder = container.querySelector('#ds-sources');
        Api.get('/datasources').then(function (data) {
          const columns = [
            { key: 'name', label: '名称' },
            { key: 'file_name', label: '文件', render: function (row) { return '<span class="muted mono">' + UI.esc(row.file_name || '-') + '</span>'; } },
            { key: 'row_count', label: '行数', align: 'right', render: function (row) { return UI.num(row.row_count, 0); } },
            { key: 'created_at', label: '导入时间', render: function (row) { return UI.esc(UI.time(row.created_at)); } }
          ];
          holder.innerHTML = UI.table(columns, data.rows || [], { empty: '暂无数据源记录' });
        }).catch(function (err) {
          UI.error(holder, err.message);
        });
      };

      keyword.addEventListener('input', UI.debounce(load, 300));
      groupSelect.addEventListener('change', load);
      statusSelect.addEventListener('change', load);
      load();
      loadSources();
    }
  };
})();
