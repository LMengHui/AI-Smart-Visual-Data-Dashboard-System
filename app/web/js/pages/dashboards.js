(function () {
  const Views = window.Views || (window.Views = {});
  const GROUP_MAP = { media: '媒体投放', business: '商务合作', promotion: '推广拉新', compute: '算力资源' };

  function openCreateDialog(done) {
    const groups = ((App.state.meta || {}).groups || []).map(function (item) {
      return { value: item.code, label: item.name };
    });
    const now = new Date();
    const defaultName = '运营看板 ' + (now.getMonth() + 1) + '-' + now.getDate();
    const dialog = UI.layer(
      UI.field('看板名称', UI.input('name', defaultName)) +
      UI.field('业务域', UI.select('group_code', groups, groups.length ? groups[0].value : 'media')) +
      UI.field('说明', '<textarea class="textarea" name="description" rows="2" placeholder="这份看板面向谁、回答什么问题"></textarea>'),
      {
        title: '新建看板',
        footer: [
          { label: '取消', onClick: function (ctx) { ctx.close(); } },
          { label: '创建并设计', kind: 'primary', onClick: function (ctx) {
              const form = UI.readForm(ctx.body);
              if (!form.name) {
                UI.toast('请填写看板名称', 'err');
                return;
              }
              Api.post('/dashboards', {
                name: form.name,
                group_code: form.group_code,
                description: form.description
              }).then(function (row) {
                ctx.close();
                UI.toast('看板已创建，正在打开设计器', 'ok');
                window.location.hash = '#/designer/' + row.id;
              }).catch(App.toastError);
            } }
        ]
      }
    );
    return dialog;
  }

  function openVersions(dashboard, done) {
    const dialog = UI.layer('<div id="ver-body" class="small muted">正在读取版本</div>', {
      title: '发布版本 · ' + dashboard.name,
      size: 'wide'
    });
    const holder = dialog.body.querySelector('#ver-body');
    Api.get('/dashboards/' + dashboard.id + '/versions').then(function (data) {
      const rows = data.rows || [];
      const columns = [
        { key: 'version_no', label: '版本', render: function (row) { return 'V' + row.version_no; } },
        { key: 'note', label: '发布说明', render: function (row) { return UI.esc(row.note || '-'); } },
        { key: 'created_at', label: '发布时间', render: function (row) { return UI.esc(UI.time(row.created_at)); } },
        { key: 'op', label: '操作', render: function (row) {
            return '<span class="op" data-version="' + row.id + '">回滚到此版本</span>';
          } }
      ];
      holder.innerHTML = UI.table(columns, rows, { empty: '还没有发布记录，发布后可用于回滚' });
      holder.querySelectorAll('[data-version]').forEach(function (element) {
        element.addEventListener('click', function () {
          const versionId = Number(element.getAttribute('data-version'));
          UI.confirm('回滚会用该版本的配置覆盖当前页签与组件，确定继续？').then(function (ok) {
            if (!ok) return;
            Api.post('/dashboards/' + dashboard.id + '/rollback', { version_id: versionId }).then(function () {
              UI.toast('已回滚到所选版本', 'ok');
              dialog.close();
              done();
            }).catch(App.toastError);
          });
        });
      });
    }).catch(function (err) {
      UI.error(holder, err.message);
    });
    return dialog;
  }

  function openShare(dashboard) {
    Api.post('/dashboards/' + dashboard.id + '/share', {}).then(function (data) {
      const url = window.location.origin + '/#/share/' + data.token;
      UI.layer(
        '<div class="stack">' +
          '<div class="small muted">该链接为只读分享，打开后可查看同源数据的实时大屏，无需登录。</div>' +
          '<input class="input wide mono" id="share-url" value="' + UI.esc(url) + '" readonly>' +
        '</div>',
        {
          title: '分享看板 · ' + dashboard.name,
          footer: [
            { label: '关闭', onClick: function (ctx) { ctx.close(); } },
            { label: '复制链接', kind: 'primary', onClick: function (ctx) {
                const input = ctx.body.querySelector('#share-url');
                input.select();
                try {
                  document.execCommand('copy');
                  UI.toast('链接已复制', 'ok');
                } catch (err) {
                  UI.toast('复制失败，请手工复制', 'err');
                }
              } },
            { label: '打开大屏', onClick: function (ctx) { ctx.close(); window.open(url, '_blank'); } }
          ]
        }
      );
    }).catch(App.toastError);
  }

  function openTemplates(done) {
    const drawer = UI.drawer({
      title: '看板模板库',
      body: '<div class="small muted mb-8">内置四大业务域的常用看板结构，套用后可直接修改组件与口径。</div>' +
        '<div id="tpl-stats" class="small muted mb-8"></div><div id="tpl-list" class="stack"></div>'
    });
    const listHolder = drawer.body.querySelector('#tpl-list');
    const statsHolder = drawer.body.querySelector('#tpl-stats');
    const load = function () {
      UI.loading(listHolder, '正在读取模板');
      Api.get('/templates').then(function (data) {
        const rows = data.rows || [];
        const stats = data.stats || {};
        statsHolder.textContent = '共 ' + (stats.total || 0) + ' 个模板，可直接使用 ' + (stats.ready || 0) +
          ' 个，累计 ' + (stats.widgets || 0) + ' 个组件';
        listHolder.innerHTML = rows.map(function (row) {
          return '<div class="card"><div class="card-body">' +
            '<div class="row"><div class="grow"><div style="font-weight:600">' + UI.esc(row.name) + '</div>' +
              '<div class="small muted mt-8">' + UI.esc(row.description) + '</div></div>' +
              UI.tag(row.group_name, 'brand') + UI.tag(row.ready ? '可直接套用' : '缺少指标', row.ready ? 'teal' : 'rose') + '</div>' +
            '<div class="row wrap mt-8">' + UI.tag(row.pages + ' 个页签', 'grey') + UI.tag(row.widgets + ' 个组件', 'grey') +
              (row.custom ? UI.tag('自定义', 'violet') : '') + '</div>' +
            '<div class="row mt-12"><button class="btn sm" data-preview="' + UI.esc(row.code) + '">预览结构</button>' +
              '<button class="btn sm primary" data-apply="' + UI.esc(row.code) + '" ' + (row.ready ? '' : 'disabled') + '>套用模板</button>' +
              (row.custom ? '<button class="btn sm ghost" data-remove="' + UI.esc(row.code) + '">删除</button>' : '') +
            '</div></div></div>';
        }).join('') || '<div class="empty">暂无模板</div>';
        listHolder.querySelectorAll('[data-preview]').forEach(function (button) {
          button.addEventListener('click', function () {
            const code = button.getAttribute('data-preview');
            Api.get('/templates/' + encodeURIComponent(code), { days: 30 }).then(function (data) {
              const body = (data.pages || []).map(function (page) {
                return '<div class="small" style="margin-bottom:10px"><b>' + UI.esc(page.name) + '</b>' +
                  '<div class="small muted">' + (page.widgets || []).map(function (widget) {
                    return UI.tag(widget.type + ' · ' + widget.title, 'grey');
                  }).join(' ') + '</div></div>';
              }).join('');
              UI.layer('<div class="stack">' + body + '</div>', { title: '模板结构 · ' + data.name, size: 'wide' });
            }).catch(App.toastError);
          });
        });
        listHolder.querySelectorAll('[data-apply]').forEach(function (button) {
          button.addEventListener('click', function () {
            const code = button.getAttribute('data-apply');
            button.disabled = true;
            button.textContent = '正在生成…';
            Api.post('/templates/' + encodeURIComponent(code) + '/apply', {}).then(function (result) {
              UI.toast('已生成看板「' + result.dashboard.name + '」，共 ' + result.widgets + ' 个组件', 'ok');
              drawer.close();
              if (done) done();
            }).catch(function (err) {
              button.disabled = false;
              button.textContent = '套用模板';
              UI.toast(err.message, 'err');
            });
          });
        });
        listHolder.querySelectorAll('[data-remove]').forEach(function (button) {
          button.addEventListener('click', function () {
            const code = button.getAttribute('data-remove');
            UI.confirm('删除该自定义模板？内置模板不受影响。').then(function (ok) {
              if (!ok) return;
              Api.del('/templates/' + encodeURIComponent(code)).then(function () {
                UI.toast('模板已删除', 'ok');
                load();
              }).catch(App.toastError);
            });
          });
        });
      }).catch(function (err) {
        UI.error(listHolder, err.message);
      });
    };
    load();
    return drawer;
  }

  Views.dashboards = {
    title: '看板管理',
    sub: '以配置驱动的大屏，可拖拽调整后发布版本',
    render: function (container) {
      container.innerHTML =
        '<div class="page-head"><div><h2>看板管理</h2>' +
          '<p>每个看板由若干页签组成，页签内按 12 列栅格摆放图表组件</p></div><div class="grow"></div>' +
          '<div class="btn-row" id="db-actions"></div></div>' +
        '<div class="filter-bar">' +
          '<div class="search">⌕<input id="db-keyword" placeholder="搜索看板名称"></div>' +
          '<select class="select" id="db-group"><option value="">全部业务域</option>' +
            ((App.state.meta || {}).groups || []).map(function (item) {
              return '<option value="' + item.code + '">' + item.name + '</option>';
            }).join('') + '</select>' +
          '<select class="select" id="db-status"><option value="">全部状态</option>' +
            '<option value="published">已发布</option><option value="draft">草稿</option></select>' +
          '<div class="grow"></div><span class="small muted" id="db-count"></span>' +
        '</div>' +
        '<div class="grid auto-320" id="db-grid"></div>';

      const grid = container.querySelector('#db-grid');
      const keyword = container.querySelector('#db-keyword');
      const groupSelect = container.querySelector('#db-group');
      const statusSelect = container.querySelector('#db-status');
      const countHolder = container.querySelector('#db-count');

      const templateButton = document.createElement('button');
      templateButton.className = 'btn';
      templateButton.textContent = '模板库';
      templateButton.addEventListener('click', function () {
        openTemplates(load);
      });
      container.querySelector('#db-actions').appendChild(templateButton);

      if (App.can('dashboard.edit')) {
        const button = document.createElement('button');
        button.className = 'btn primary';
        button.textContent = '＋ 新建看板';
        button.addEventListener('click', function () {
          openCreateDialog(load);
        });
        container.querySelector('#db-actions').appendChild(button);
      }

      const load = function () {
        UI.loading(grid, '正在读取看板');
        Api.get('/dashboards', {
          keyword: keyword.value.trim(),
          group: groupSelect.value,
          status: statusSelect.value
        }).then(function (data) {
          const rows = data.rows || [];
          const counts = data.counts || {};
          countHolder.textContent = '共 ' + rows.length + ' 张 · 已发布 ' + (counts.published || 0) + ' · 组件 ' + (counts.widgets || 0) + ' 个';
          if (!rows.length) {
            grid.innerHTML = '<div class="card"><div class="empty"><span class="big">▣</span>还没有看板，先新建一张运营大屏</div></div>';
            return;
          }
          grid.innerHTML = rows.map(function (row) {
            const published = row.status === 'published';
            return '<div class="card" data-id="' + row.id + '">' +
              '<div class="card-body">' +
                '<div class="row"><div class="grow"><div style="font-weight:600;font-size:14px">' + UI.esc(row.name) + '</div>' +
                  '<div class="small muted mono">' + UI.esc(row.code) + '</div></div>' +
                  (published ? UI.tag('已发布', 'teal') : UI.tag('草稿', 'amber')) + '</div>' +
                '<div class="small muted mt-8" style="min-height:36px;line-height:1.8">' + UI.esc(row.description || '暂无说明') + '</div>' +
                '<div class="row wrap mt-8">' +
                  UI.tag(GROUP_MAP[row.group_code] || row.group_code, 'brand') +
                  UI.tag((row.page_count || 0) + ' 页签', 'grey') +
                  UI.tag((row.version_count || 0) + ' 个版本', 'grey') +
                '</div>' +
                '<div class="row mt-12">' +
                  '<button class="btn sm soft" data-act="design">设计</button>' +
                  '<button class="btn sm" data-act="screen">大屏</button>' +
                  '<button class="btn sm" data-act="share">分享</button>' +
                  '<div class="grow"></div>' +
                  '<button class="btn sm ghost" data-act="more">⋯</button>' +
                '</div>' +
              '</div>' +
            '</div>';
          }).join('');
          grid.querySelectorAll('[data-act]').forEach(function (element) {
            element.addEventListener('click', function (event) {
              event.stopPropagation();
              const card = element.closest('[data-id]');
              const id = Number(card.getAttribute('data-id'));
              const row = rows.find(function (item) { return item.id === id; });
              const act = element.getAttribute('data-act');
              if (act === 'design') window.location.hash = '#/designer/' + id;
              else if (act === 'screen') window.location.hash = '#/screen/' + id;
              else if (act === 'share') openShare(row);
              else if (act === 'more') openMore(row, load);
            });
          });
        }).catch(function (err) {
          UI.error(grid, err.message);
        });
      };

      keyword.addEventListener('input', UI.debounce(load, 300));
      groupSelect.addEventListener('change', load);
      statusSelect.addEventListener('change', load);
      load();
    }
  };

  function openMore(dashboard, done) {
    const actions = [
      {
        label: '发布当前配置',
        onClick: function () {
          Api.post('/dashboards/' + dashboard.id + '/publish', { note: '手工发布' }).then(function (data) {
            UI.toast('已发布 V' + data.version, 'ok');
            done();
          }).catch(App.toastError);
        }
      },
      {
        label: '查看发布版本',
        onClick: function () {
          openVersions(dashboard, done);
        }
      },
      {
        label: '复制为副本',
        onClick: function () {
          Api.post('/dashboards/' + dashboard.id + '/duplicate', {}).then(function (row) {
            UI.toast('已复制为「' + row.name + '」', 'ok');
            done();
          }).catch(App.toastError);
        }
      },
      {
        label: '删除看板',
        danger: true,
        onClick: function () {
          UI.confirm('删除看板「' + dashboard.name + '」及其页签配置，不可恢复。', { danger: true }).then(function (ok) {
            if (!ok) return;
            Api.del('/dashboards/' + dashboard.id).then(function () {
              UI.toast('看板已删除', 'ok');
              done();
            }).catch(App.toastError);
          });
        }
      }
    ];
    UI.layer('<div class="stack" id="more-list"></div>', { title: '更多操作 · ' + dashboard.name, size: 'narrow' });
    const holder = document.querySelector('#more-list');
    actions.forEach(function (action) {
      const button = document.createElement('button');
      button.className = 'btn block ' + (action.danger ? 'danger' : '');
      button.textContent = action.label;
      button.addEventListener('click', function () {
        action.onClick();
      });
      holder.appendChild(button);
    });
  }
})();
