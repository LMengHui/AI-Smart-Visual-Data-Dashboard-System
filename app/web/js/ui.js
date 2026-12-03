(function () {
  const ICONS = {
    overview: '▤',
    data: '▦',
    metric: '◈',
    dashboard: '▣',
    alert: '◔',
    report: '◫',
    audit: '◍',
    system: '⚙'
  };

  function esc(value) {
    if (value === null || value === undefined) return '';
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function num(value, decimals) {
    const digit = decimals === undefined ? 2 : decimals;
    const number = Number(value);
    if (!isFinite(number)) return '0';
    const fixed = number.toFixed(digit);
    const parts = fixed.split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return parts.join('.');
  }

  function compact(value) {
    const number = Number(value) || 0;
    const abs = Math.abs(number);
    if (abs >= 100000000) return (number / 100000000).toFixed(2) + '亿';
    if (abs >= 10000) return (number / 10000).toFixed(2) + '万';
    return num(number, abs >= 100 ? 0 : 2);
  }

  function percent(value, total) {
    const base = Number(total) || 0;
    if (!base) return '0.0%';
    return ((Number(value) || 0) / base * 100).toFixed(1) + '%';
  }

  function bytes(value) {
    let size = Number(value) || 0;
    const units = ['B', 'KB', 'MB', 'GB'];
    let index = 0;
    while (size >= 1024 && index < units.length - 1) {
      size /= 1024;
      index += 1;
    }
    return size.toFixed(index === 0 ? 0 : 1) + ' ' + units[index];
  }

  function time(value) {
    if (!value) return '-';
    return String(value).replace('T', ' ').slice(0, 19);
  }

  function debounce(fn, wait) {
    let timer = null;
    return function () {
      const args = arguments;
      const context = this;
      window.clearTimeout(timer);
      timer = window.setTimeout(function () {
        fn.apply(context, args);
      }, wait || 260);
    };
  }

  function node(html) {
    const holder = document.createElement('div');
    holder.innerHTML = html.trim();
    return holder.firstElementChild;
  }

  function toast(message, kind) {
    const host = document.getElementById('toast-host');
    const item = document.createElement('div');
    item.className = 'toast ' + (kind || 'info');
    const mark = kind === 'err' ? '✕' : kind === 'ok' ? '✓' : 'i';
    item.innerHTML = '<b>' + mark + '</b><span>' + esc(message) + '</span>';
    host.appendChild(item);
    window.setTimeout(function () {
      item.style.transition = 'opacity .2s, transform .2s';
      item.style.opacity = '0';
      item.style.transform = 'translateY(-6px)';
      window.setTimeout(function () {
        item.remove();
      }, 220);
    }, 3200);
  }

  function layer(bodyHtml, options) {
    const opt = options || {};
    const mask = document.createElement('div');
    mask.className = 'modal-mask';
    const box = node(
      '<div class="modal ' + (opt.size || '') + '">' +
        '<div class="modal-head"><h3>' + esc(opt.title || '') + '</h3><span class="close">✕</span></div>' +
        '<div class="modal-body"></div>' +
        '</div>'
    );
    const close = function () {
      mask.remove();
      document.removeEventListener('keydown', onKey);
    };
    const onKey = function (event) {
      if (event.key === 'Escape') close();
    };
    box.querySelector('.close').addEventListener('click', close);
    mask.addEventListener('click', function (event) {
      if (event.target === mask && opt.maskClose !== false) close();
    });
    document.addEventListener('keydown', onKey);
    const body = box.querySelector('.modal-body');
    if (typeof bodyHtml === 'string') body.innerHTML = bodyHtml;
    else if (bodyHtml) body.appendChild(bodyHtml);
    if (opt.footer) {
      const foot = node('<div class="modal-foot"></div>');
      opt.footer.forEach(function (button) {
        const element = document.createElement('button');
        element.className = 'btn ' + (button.kind || '');
        element.textContent = button.label;
        element.addEventListener('click', function () {
          if (button.onClick) button.onClick({ close: close, body: body, button: element });
          else close();
        });
        foot.appendChild(element);
      });
      box.appendChild(foot);
    }
    mask.appendChild(box);
    document.getElementById('layer-host').appendChild(mask);
    return { close: close, body: body, box: box };
  }

  function confirm(message, options) {
    const opt = options || {};
    return new Promise(function (resolve) {
      const dialog = layer('<div style="line-height:1.9;font-size:13px;color:#344054">' + esc(message) + '</div>', {
        title: opt.title || '请确认',
        size: 'narrow',
        footer: [
          {
            label: '取消',
            onClick: function (ctx) {
              ctx.close();
              resolve(false);
            }
          },
          {
            label: opt.okText || '确定',
            kind: opt.danger ? 'primary' : 'primary',
            onClick: function (ctx) {
              ctx.close();
              resolve(true);
            }
          }
        ]
      });
      dialog.box.querySelector('.close').addEventListener('click', function () {
        resolve(false);
      });
    });
  }

  function drawer(options) {
    const opt = options || {};
    const mask = document.createElement('div');
    mask.className = 'drawer-mask';
    const panel = node(
      '<aside class="drawer">' +
        '<div class="drawer-head"><h3>' + esc(opt.title || '') + '</h3>' +
        '<div class="row" id="drawer-actions"></div><span class="close op" style="color:#98a2b3;cursor:pointer">✕</span></div>' +
        '<div class="drawer-body"></div>' +
        '</aside>'
    );
    const close = function () {
      mask.remove();
      panel.remove();
    };
    mask.addEventListener('click', close);
    panel.querySelector('.close').addEventListener('click', close);
    const body = panel.querySelector('.drawer-body');
    if (typeof opt.body === 'string') body.innerHTML = opt.body;
    else if (opt.body) body.appendChild(opt.body);
    (opt.actions || []).forEach(function (button) {
      const element = document.createElement('button');
      element.className = 'btn sm ' + (button.kind || '');
      element.textContent = button.label;
      element.addEventListener('click', function () {
        button.onClick({ close: close, body: body });
      });
      panel.querySelector('#drawer-actions').appendChild(element);
    });
    document.getElementById('layer-host').appendChild(mask);
    document.getElementById('layer-host').appendChild(panel);
    return { close: close, body: body, panel: panel };
  }

  function table(columns, rows, options) {
    const opt = options || {};
    if (!rows || !rows.length) {
      return '<div class="empty"><span class="big">◌</span>' + esc(opt.empty || '暂无数据') + '</div>';
    }
    const head = columns.map(function (column) {
      return '<th class="' + (column.align === 'right' ? 'num' : '') + '">' + esc(column.label) + '</th>';
    }).join('');
    const body = rows.map(function (row, index) {
      const cells = columns.map(function (column) {
        let content;
        if (typeof column.render === 'function') content = column.render(row, index);
        else content = esc(row[column.key]);
        return '<td class="' + (column.align === 'right' ? 'num' : '') + ' ' + (column.cls || '') + '">' + content + '</td>';
      }).join('');
      return '<tr data-index="' + index + '">' + cells + '</tr>';
    }).join('');
    return '<div class="table-wrap"><table class="data"><thead><tr>' + head + '</tr></thead><tbody>' + body + '</tbody></table></div>';
  }

  function tag(text, kind) {
    return '<span class="tag ' + (kind || '') + '">' + esc(text) + '</span>';
  }

  function field(label, control, hint) {
    return '<div class="field"><label>' + esc(label) + '</label>' + control +
      (hint ? '<span class="hint">' + esc(hint) + '</span>' : '') + '</div>';
  }

  function select(name, options, value, extra) {
    const attrs = extra || '';
    const items = options.map(function (item) {
      const selected = String(item.value) === String(value) ? ' selected' : '';
      return '<option value="' + esc(item.value) + '"' + selected + '>' + esc(item.label) + '</option>';
    }).join('');
    return '<select class="select" name="' + esc(name) + '" ' + attrs + '>' + items + '</select>';
  }

  function input(name, value, extra) {
    return '<input class="input" name="' + esc(name) + '" value="' + esc(value === undefined ? '' : value) + '" ' + (extra || '') + '>';
  }

  function readForm(scope) {
    const result = {};
    scope.querySelectorAll('[name]').forEach(function (element) {
      if (element.type === 'checkbox') result[element.name] = element.checked;
      else result[element.name] = element.value;
    });
    return result;
  }

  function loading(target, text) {
    if (!target) return;
    target.innerHTML = '<div class="empty"><span class="big">◍</span>' + esc(text || '正在加载…') + '</div>';
  }

  function error(target, message) {
    if (!target) return;
    target.innerHTML = '<div class="empty"><span class="big">⚠</span>' + esc(message || '加载失败') + '</div>';
  }

  function icon(name) {
    return ICONS[name] || '•';
  }

  window.UI = {
    esc: esc,
    num: num,
    compact: compact,
    percent: percent,
    bytes: bytes,
    time: time,
    debounce: debounce,
    toast: toast,
    layer: layer,
    confirm: confirm,
    drawer: drawer,
    table: table,
    tag: tag,
    field: field,
    select: select,
    input: input,
    readForm: readForm,
    loading: loading,
    error: error,
    icon: icon
  };
})();
