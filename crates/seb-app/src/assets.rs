use gdk_pixbuf::prelude::PixbufLoaderExt;
use gdk_pixbuf::{Pixbuf, PixbufLoader};
use gtk::prelude::WidgetExt;

pub const ICON_SEB_PNG: &[u8] = include_bytes!("../../../assets/icons/safe-exam-browser-64.png");
pub const ICON_ABOUT_SVG: &[u8] = include_bytes!("../../../assets/taskbar/about.svg");
pub const ICON_AUDIO_100_SVG: &[u8] = include_bytes!("../../../assets/taskbar/audio_100.svg");
pub const ICON_AUDIO_66_SVG: &[u8] = include_bytes!("../../../assets/taskbar/audio_66.svg");
pub const ICON_AUDIO_33_SVG: &[u8] = include_bytes!("../../../assets/taskbar/audio_33.svg");
pub const ICON_AUDIO_MUTED_SVG: &[u8] = include_bytes!("../../../assets/taskbar/audio_muted.svg");
pub const ICON_AUDIO_NONE_SVG: &[u8] = include_bytes!("../../../assets/taskbar/audio_no_device.svg");
pub const ICON_BACK_SVG: &[u8] = include_bytes!("../../../assets/taskbar/back.svg");
pub const ICON_BATTERY_SVG: &[u8] = include_bytes!("../../../assets/taskbar/battery.svg");
pub const ICON_FORWARD_SVG: &[u8] = include_bytes!("../../../assets/taskbar/forward.svg");
pub const ICON_HAND_LOWERED_SVG: &[u8] = include_bytes!("../../../assets/taskbar/hand_lowered.svg");
pub const ICON_HAND_RAISED_SVG: &[u8] = include_bytes!("../../../assets/taskbar/hand_raised.svg");
pub const ICON_HOME_SVG: &[u8] = include_bytes!("../../../assets/taskbar/home.svg");
pub const ICON_LOG_SVG: &[u8] = include_bytes!("../../../assets/taskbar/log.svg");
pub const ICON_NETWORK_WIRED_SVG: &[u8] = include_bytes!("../../../assets/taskbar/network_wired.svg");
pub const ICON_PROCTORING_SVG: &[u8] = include_bytes!("../../../assets/taskbar/proctoring.svg");
pub const ICON_RELOAD_SVG: &[u8] = include_bytes!("../../../assets/taskbar/reload.svg");
pub const ICON_SHUTDOWN_SVG: &[u8] = include_bytes!("../../../assets/taskbar/shutdown.svg");
pub const ICON_VERIFICATOR_SVG: &[u8] = include_bytes!("../../../assets/taskbar/verificator.svg");
pub const ICON_WIFI_0_SVG: &[u8] = include_bytes!("../../../assets/taskbar/wifi_0.svg");
pub const ICON_WIFI_33_SVG: &[u8] = include_bytes!("../../../assets/taskbar/wifi_33.svg");
pub const ICON_WIFI_66_SVG: &[u8] = include_bytes!("../../../assets/taskbar/wifi_66.svg");
pub const ICON_WIFI_100_SVG: &[u8] = include_bytes!("../../../assets/taskbar/wifi_100.svg");

pub const BLOCKED_PAGE_HTML: &str = r#"<!DOCTYPE html>
<html style="height: 100%; width: 100%">
<head><meta charset="utf-8" /><title>Blocked</title></head>
<body style="background-color: lightgray; display: table; font-family: sans-serif; height: 98%; text-align: center; width: 99%; color: black;">
  <div style="display: table-cell; vertical-align: middle">
    <p style="font-weight: bold">Access to this resource is not allowed according to the current SEB configuration.</p>
    <p style="color: #696969; font-size: 13px;">%%URL%%</p>
    <a href="seb-internal://back" style="display: inline-block; text-decoration: none; color: black; background-color: #f0f0f0; border: 1px solid #b0b0b0; border-radius: 3px; cursor: pointer; padding: 6px 16px; font-size: 13px;">&#x2B60; Back</a>
  </div>
</body>
</html>"#;

#[allow(dead_code)]
pub const BLOCKED_CONTENT_HTML: &str = r#"<!DOCTYPE html>
<html style="height: 100%; width: 100%">
<head><meta charset="utf-8" /><title>Blocked Content</title></head>
<body style="background-color: lightgray; display: table; font-family: sans-serif; height: 98%; text-align: center; width: 99%; color: black;">
  <div style="display: table-cell; vertical-align: middle">
    <p style="font-weight: bold">Blocked content</p>
  </div>
</body>
</html>"#;

pub const TLS_ERROR_HTML: &str = r#"<!DOCTYPE html>
<html style="height: 100%; width: 100%">
<head><meta charset="utf-8" /><title>Certificate Error</title></head>
<body style="background-color: lightgray; display: table; font-family: sans-serif; height: 98%; text-align: center; width: 99%; color: black;">
  <div style="display: table-cell; vertical-align: middle">
    <p style="font-weight: bold">SSL/TLS certificate verification failed for this resource.</p>
    <p style="color: #696969; font-size: 13px;">%%URL%%</p>
    <a href="seb-internal://back" style="display: inline-block; text-decoration: none; color: black; background-color: #f0f0f0; border: 1px solid #b0b0b0; border-radius: 3px; cursor: pointer; padding: 6px 16px; font-size: 13px;">&#x2B60; Back</a>
  </div>
</body>
</html>"#;

pub const LOAD_ERROR_HTML: &str = r#"<!DOCTYPE html>
<html style="height: 100%; width: 100%">
<head><meta charset="utf-8" /><title>%%TITLE%%</title></head>
<body style="background-color: lightgray; display: table; font-family: sans-serif; height: 98%; text-align: center; width: 99%; color: black;">
  <div style="display: table-cell; vertical-align: middle">
    <p style="font-weight: bold">%%HEADING%%</p>
    <p style="color: #696969; font-size: 13px;">%%URL%%</p>
    <p style="color: #696969; font-size: 12px;">%%REASON%%</p>
    <div style="margin-top: 10px;">
      <a href="seb-internal://back" style="display: inline-block; text-decoration: none; color: black; background-color: #f0f0f0; border: 1px solid #b0b0b0; border-radius: 3px; cursor: pointer; padding: 6px 16px; font-size: 13px; margin: 0 4px;">&#x2B60; %%BACK%%</a>
      <a href="seb-internal://retry" style="display: inline-block; text-decoration: none; color: black; background-color: #f0f0f0; border: 1px solid #b0b0b0; border-radius: 3px; cursor: pointer; padding: 6px 16px; font-size: 13px; margin: 0 4px;">&#x21BB; %%RETRY%%</a>
    </div>
  </div>
</body>
</html>"#;

pub const SEB_API_JS_TEMPLATE: &str = r#"(function () {
  'use strict';
  var callbacks = Object.create(null);
  var nextRequestId = 0;

  var updateKeys = function (callback) {
    var requestId = String(++nextRequestId);
    if (typeof callback === 'function') {
      callbacks[requestId] = callback;
    }
    try {
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.sebSecurity) {
        window.webkit.messageHandlers.sebSecurity.postMessage(JSON.stringify({
          id: requestId,
          url: window.location.href
        }));
      }
    } catch (e) {}
  };

  window.__sebApplyKeys = function (id, bek, ck) {
    window.SafeExamBrowser.security.browserExamKey = bek || '';
    window.SafeExamBrowser.security.configKey = ck || '';
    var cb = callbacks[id];
    delete callbacks[id];
    if (typeof cb === 'function') {
      try { cb(); } catch (e) {}
    }
  };

  window.SafeExamBrowser = {
    version: '%%SEB_VERSION%%',
    security: {
      browserExamKey: '%%INITIAL_BEK%%',
      configKey: '%%INITIAL_CK%%',
      updateKeys: updateKeys
    }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { updateKeys(); }, { once: true });
  } else {
    updateKeys();
  }
  window.addEventListener('popstate', function () { updateKeys(); });
}());"#;

pub const PAGE_ZOOM_BLOCK_JS: &str = r#"(function () {
  'use strict';
  document.addEventListener('wheel', function (e) {
    if (e.ctrlKey) {
      e.preventDefault();
      e.stopPropagation();
    }
  }, { capture: true, passive: false });
}());"#;

/// Workaround for WebKitGTK 2.54 + libsoup 3.8 top-level cross-site navigation bug
/// where `WebCookieCache` / `libsoup` `SameSite=Lax` filtering can return an empty
/// string on immediate `document.cookie` read-after-write even though
/// `WebKitNetworkProcess` accepted and persisted the cookie (e.g. OIDC/SSO login
/// flows that verify cookies synchronously via `document.cookie`).
pub const COOKIE_READBACK_WORKAROUND_JS: &str = r#"(function () {
  'use strict';
  if (window.top !== window.self) return;
  if (location.protocol !== 'http:' && location.protocol !== 'https:') return;

  var desc = Object.getOwnPropertyDescriptor(Document.prototype, 'cookie')
    || Object.getOwnPropertyDescriptor(HTMLDocument.prototype, 'cookie');
  if (!desc || typeof desc.get !== 'function' || typeof desc.set !== 'function') return;

  var pending = Object.create(null);
  var upgraded = Object.create(null);
  var pendingCount = 0;
  var FALLBACK_TTL_MS = 30000;

  function defaultCookiePath(pathname) {
    if (!pathname || pathname.charAt(0) !== '/') return '/';
    var lastSlash = pathname.lastIndexOf('/');
    if (lastSlash <= 0) return '/';
    return pathname.slice(0, lastSlash);
  }

  function pathMatches(cookiePath, currentPath) {
    var cur = currentPath || '/';
    if (cur === cookiePath) return true;
    if (cur.indexOf(cookiePath) !== 0) return false;
    return cookiePath.charAt(cookiePath.length - 1) === '/' || cur.charAt(cookiePath.length) === '/';
  }

  function domainMatches(cookieDomain, host) {
    if (!cookieDomain) return true;
    var h = (host || '').toLowerCase();
    var d = cookieDomain.replace(/^\./, '').toLowerCase();
    if (!d) return true;
    if (d === h) return true;
    if (d.indexOf('.') === -1) return false;
    return h.length > d.length && h.slice(h.length - d.length - 1) === '.' + d;
  }

  function parseCookieAssignment(raw) {
    var parts = raw.split(';');
    var first = parts[0] || '';
    var eq = first.indexOf('=');
    if (eq === -1) return null;
    var name = first.slice(0, eq).trim();
    if (!name) return null;
    var value = first.slice(eq + 1).trim();

    var domain = '';
    var path = '';
    var isSecure = false;
    var isHttpOnly = false;
    var hasSameSite = false;
    var hasMaxAge = false;
    var maxAge = 0;
    var hasExpires = false;
    var expiresMs = 0;

    for (var i = 1; i < parts.length; i++) {
      var seg = parts[i].trim();
      if (!seg) continue;
      var aeq = seg.indexOf('=');
      var k = (aeq === -1 ? seg : seg.slice(0, aeq)).trim().toLowerCase();
      var v = aeq === -1 ? '' : seg.slice(aeq + 1).trim();
      if (k === 'domain') {
        domain = v;
      } else if (k === 'path') {
        path = v;
      } else if (k === 'secure') {
        isSecure = true;
      } else if (k === 'httponly') {
        isHttpOnly = true;
      } else if (k === 'samesite') {
        hasSameSite = true;
      } else if (k === 'max-age') {
        var parsedAge = parseInt(v, 10);
        if (!isNaN(parsedAge)) {
          hasMaxAge = true;
          maxAge = parsedAge;
        }
      } else if (k === 'expires') {
        var parsedExp = Date.parse(v);
        if (!isNaN(parsedExp)) {
          hasExpires = true;
          expiresMs = parsedExp;
        }
      }
    }

    var now = Date.now();
    var isDelete = false;
    var expiresAt = Infinity;
    if (hasMaxAge) {
      if (maxAge <= 0) isDelete = true;
      else expiresAt = now + maxAge * 1000;
    } else if (hasExpires) {
      if (expiresMs <= now) isDelete = true;
      else expiresAt = expiresMs;
    }

    var resolvedPath = (path && path.charAt(0) === '/')
      ? path
      : defaultCookiePath(location.pathname || '/');

    return {
      name: name,
      value: value,
      domain: domain,
      path: resolvedPath,
      isSecure: isSecure,
      isHttpOnly: isHttpOnly,
      hasSameSite: hasSameSite,
      isDelete: isDelete,
      expiresAt: expiresAt
    };
  }

  function parseNativePairs(nativeStr) {
    var pairs = [];
    if (!nativeStr) return pairs;
    var parts = nativeStr.split(';');
    for (var i = 0; i < parts.length; i++) {
      var seg = parts[i].trim();
      if (!seg) continue;
      var eq = seg.indexOf('=');
      if (eq === -1) {
        pairs.push({ name: '', value: seg, raw: seg });
      } else {
        pairs.push({
          name: seg.slice(0, eq).trim(),
          value: seg.slice(eq + 1).trim(),
          raw: seg
        });
      }
    }
    return pairs;
  }

  function nativeHasExact(pairs, name, value) {
    for (var i = 0; i < pairs.length; i++) {
      if (pairs[i].name === name && pairs[i].value === value) return true;
    }
    return false;
  }

  function nativeFirstValue(pairs, name) {
    for (var i = 0; i < pairs.length; i++) {
      if (pairs[i].name === name) return pairs[i].value;
    }
    return undefined;
  }

  function removePending(name) {
    if (pending[name]) {
      delete pending[name];
      pendingCount--;
    }
  }

  function setPending(name, entry) {
    if (!pending[name]) pendingCount++;
    pending[name] = entry;
  }

  Object.defineProperty(document, 'cookie', {
    configurable: true,
    enumerable: true,
    get: function () {
      var nativeStr = desc.get.call(this);
      if (pendingCount === 0) return nativeStr;
      try {
        var now = Date.now();
        var curPath = location.pathname || '/';
        var pairs = parseNativePairs(nativeStr);
        var out = [];
        var handled = Object.create(null);

        for (var i = 0; i < pairs.length; i++) {
          var p = pairs[i];
          var pend = p.name ? pending[p.name] : null;
          if (pend) {
            if (pend.expiresAt <= now) {
              removePending(p.name);
              out.push(p.raw);
            } else if (p.value === pend.value) {
              // Native store caught up with the write.
              removePending(p.name);
              out.push(p.raw);
            } else if (pend.prevNativeVal !== undefined && p.value === pend.prevNativeVal && pathMatches(pend.path, curPath)) {
              // Native still holds the pre-write value; present the newly written value.
              out.push(p.name + '=' + pend.value);
              handled[p.name] = true;
            } else {
              // Native holds a different (e.g. server-updated) value; trust native.
              removePending(p.name);
              out.push(p.raw);
            }
          } else {
            out.push(p.raw);
          }
        }

        for (var name in pending) {
          var entry = pending[name];
          if (!entry) continue;
          if (entry.expiresAt <= now) {
            removePending(name);
            continue;
          }
          if (!handled[name] && pathMatches(entry.path, curPath)) {
            out.push(name + '=' + entry.value);
          }
        }
        return out.join('; ');
      } catch (e) {
        return nativeStr;
      }
    },
    set: function (v) {
      var raw = String(v);
      var parsed = null;
      var prevNativeVal;
      try {
        parsed = parseCookieAssignment(raw);
        if (parsed && !parsed.isDelete) {
          prevNativeVal = nativeFirstValue(parseNativePairs(desc.get.call(this)), parsed.name);
        }
      } catch (e) {}

      // Always send the original cookie string to WebKitNetworkProcess first.
      desc.set.call(this, raw);

      if (!parsed || !navigator.cookieEnabled) return;
      try {
        if (parsed.isHttpOnly) return;
        var isHttps = location.protocol === 'https:';
        if (parsed.isSecure && !isHttps) return;
        if (!domainMatches(parsed.domain, location.hostname)) return;

        if (parsed.isDelete) {
          removePending(parsed.name);
          if (upgraded[parsed.name] && isHttps && !parsed.hasSameSite) {
            var delBase = raw.replace(/;\s*$/, '');
            desc.set.call(this, delBase + (parsed.isSecure ? '' : '; Secure') + '; SameSite=None');
          }
          return;
        }

        if (!pathMatches(parsed.path, location.pathname || '/')) return;

        // Fast path: native readback already reflects the written cookie.
        var afterPairs = parseNativePairs(desc.get.call(this));
        if (nativeHasExact(afterPairs, parsed.name, parsed.value)) {
          removePending(parsed.name);
          return;
        }

        // Layer 1: On HTTPS, retry with explicit Secure; SameSite=None so libsoup's
        // SameSite=Lax default does not hide top-level cookies after cross-site redirect.
        if (isHttps && !parsed.hasSameSite) {
          var base = raw.replace(/;\s*$/, '');
          desc.set.call(this, base + (parsed.isSecure ? '' : '; Secure') + '; SameSite=None');
          upgraded[parsed.name] = true;
          var retryPairs = parseNativePairs(desc.get.call(this));
          if (nativeHasExact(retryPairs, parsed.name, parsed.value)) {
            removePending(parsed.name);
            return;
          }
        }

        // Layer 2: Short-lived write-through fallback while WebCookieCache catches up
        // with WebKitNetworkProcess (which already stored the cookie).
        var cappedExpiry = Math.min(parsed.expiresAt, Date.now() + FALLBACK_TTL_MS);
        setPending(parsed.name, {
          value: parsed.value,
          path: parsed.path,
          expiresAt: cappedExpiry,
          prevNativeVal: prevNativeVal
        });
      } catch (e) {}
    }
  });
}());"#;

pub const CLIPBOARD_BLOCK_JS: &str = r#"(function () {
  'use strict';
  ['copy', 'cut', 'paste'].forEach(function (ev) {
    document.addEventListener(ev, function (e) {
      e.preventDefault();
      e.stopImmediatePropagation();
    }, true);
  });
}());"#;

pub const CLIPBOARD_ISOLATED_JS: &str = r#"(function () {
  'use strict';
  var state = { id: '', content: '' };

  function encodeBase64(str) {
    try {
      var bytes = new TextEncoder().encode(str);
      var bin = '';
      for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      return btoa(bin);
    } catch (e) { return ''; }
  }

  function decodeBase64(b64) {
    try {
      var bin = atob(b64);
      var bytes = new Uint8Array(bin.length);
      for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      return new TextDecoder().decode(bytes);
    } catch (e) { return ''; }
  }

  function isPasswordField(el) {
    return el && el.tagName === 'INPUT' && (el.type || '').toLowerCase() === 'password';
  }

  function postUpdate(text) {
    var id = String(Date.now()) + '-' + Math.random().toString(36).slice(2, 8);
    state.id = id;
    state.content = text;
    try {
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.sebClipboard) {
        window.webkit.messageHandlers.sebClipboard.postMessage(JSON.stringify({
          id: id,
          content: encodeBase64(text)
        }));
      }
    } catch (e) {}
  }

  function performCopyOrCut(isCut) {
    var el = document.activeElement;
    if (isPasswordField(el)) return;
    if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {
      var start = el.selectionStart || 0;
      var end = el.selectionEnd || 0;
      if (end > start) {
        var text = el.value.slice(start, end);
        postUpdate(text);
        if (isCut && !el.readOnly && !el.disabled) {
          el.setRangeText('', start, end, 'start');
          el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'deleteByCut' }));
        }
      }
      return;
    }
    var sel = window.getSelection();
    if (sel && sel.rangeCount > 0 && !sel.isCollapsed) {
      var txt = sel.toString();
      postUpdate(txt);
      if (isCut && (document.designMode === 'on' || (el && el.isContentEditable))) {
        sel.deleteFromDocument();
        if (el) el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'deleteByCut' }));
      }
    }
  }

  function performPaste() {
    var text = state.content || '';
    if (!text) return;
    var el = document.activeElement;
    if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {
      if (el.readOnly || el.disabled) return;
      var start = el.selectionStart || 0;
      var end = el.selectionEnd || 0;
      el.setRangeText(text, start, end, 'end');
      el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertFromPaste' }));
      return;
    }
    if (document.designMode === 'on' || (el && el.isContentEditable)) {
      var sel = window.getSelection();
      if (sel && sel.rangeCount > 0) {
        var range = sel.getRangeAt(0);
        range.deleteContents();
        var node = document.createTextNode(text);
        range.insertNode(node);
        range.setStartAfter(node);
        range.collapse(true);
        sel.removeAllRanges();
        sel.addRange(range);
        if (el) el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertFromPaste' }));
      }
    }
  }

  document.addEventListener('copy', function (e) {
    if (!e.isTrusted) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    performCopyOrCut(false);
  }, true);

  document.addEventListener('cut', function (e) {
    if (!e.isTrusted) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    performCopyOrCut(true);
  }, true);

  document.addEventListener('paste', function (e) {
    if (!e.isTrusted) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    performPaste();
  }, true);

  window.__sebClipboard = {
    update: function (id, b64) {
      if (id && id !== state.id) {
        state.id = id;
        state.content = decodeBase64(b64 || '');
      }
    },
    exec: function (cmd) {
      if (cmd === 'copy') performCopyOrCut(false);
      else if (cmd === 'cut') performCopyOrCut(true);
      else if (cmd === 'paste') performPaste();
    }
  };
}());"#;

pub fn escape_html(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.chars() {
        match ch {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&#39;"),
            _ => out.push(ch),
        }
    }
    out
}

pub fn pixbuf_from_bytes(bytes: &[u8], width: i32, height: i32) -> Option<Pixbuf> {
    let loader = PixbufLoader::new();
    loader.set_size(width, height);
    loader.write(bytes).ok()?;
    loader.close().ok()?;
    loader.pixbuf()
}

pub fn image_from_bytes(bytes: &[u8], width: i32, height: i32) -> gtk::Image {
    let img = match pixbuf_from_bytes(bytes, width, height) {
        Some(pb) => gtk::Image::from_pixbuf(Some(&pb)),
        None => gtk::Image::new(),
    };
    img.show();
    img
}

/// Dynamic battery icon matching C++ `battery_control.cpp`:
/// proportional fill with Charging (#1e88e5 + yellow bolt), Critical (#d32f2f),
/// Low (#ed6c02), Normal (#2e7d32).
pub fn dynamic_battery_image(
    percentage: i32,
    charging: bool,
    critical_thresh: f64,
    low_thresh: f64,
    size: i32,
) -> gtk::Image {
    let pct = percentage.clamp(0, 100);
    let frac = pct as f64 / 100.0;
    let fill_color = if charging {
        "#1e88e5"
    } else if frac <= critical_thresh {
        "#d32f2f"
    } else if frac <= low_thresh {
        "#ed6c02"
    } else {
        "#2e7d32"
    };
    let fill_w = (26.0 * frac).max(if pct > 0 { 1.5 } else { 0.0 });
    let bolt = if charging {
        r##"<polygon points="22,12 16,23 21,23 18,32 27,20 22,20" fill="#ffd54f" stroke="#1f1f1f" stroke-width="1.2" stroke-linejoin="round"/>"##
    } else {
        ""
    };
    let svg = format!(
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 44 44">
  <rect x="4" y="12" width="32" height="20" rx="2.5" fill="#ffffff" stroke="#1f1f1f" stroke-width="2.4"/>
  <rect x="7" y="15" width="{fill_w:.1}" height="14" rx="1" fill="{fill_color}"/>
  <rect x="36" y="17" width="4" height="10" rx="1" fill="#1f1f1f"/>
  {bolt}
</svg>"##
    );
    image_from_bytes(svg.as_bytes(), size, size)
}

pub fn minimize_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <line x1="6" y1="15.5" x2="18" y2="15.5" stroke="black" stroke-width="1.6"/>
</svg>"##
}

pub fn maximize_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <rect x="5.5" y="5.5" width="13" height="13" fill="none" stroke="black" stroke-width="1.6"/>
</svg>"##
}

pub fn restore_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <path d="M8.5 7.5 V4.5 H19.5 V15.5 H16.5" fill="none" stroke="black" stroke-width="1.6"/>
  <rect x="4.5" y="8.5" width="11" height="11" fill="none" stroke="black" stroke-width="1.6"/>
</svg>"##
}

pub fn close_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <path d="M6 6 L18 18 M18 6 L6 18" stroke="black" stroke-width="1.8" stroke-linecap="round"/>
</svg>"##
}

pub fn zoom_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <circle cx="10" cy="10" r="6" fill="none" stroke="black" stroke-width="1.8"/>
  <line x1="14.5" y1="14.5" x2="20" y2="20" stroke="black" stroke-width="1.8" stroke-linecap="round"/>
  <line x1="10" y1="7" x2="10" y2="13" stroke="black" stroke-width="1.5"/>
  <line x1="7" y1="10" x2="13" y2="10" stroke="black" stroke-width="1.5"/>
</svg>"##
}

pub fn search_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <circle cx="10" cy="10" r="6" fill="none" stroke="black" stroke-width="1.8"/>
  <line x1="14.5" y1="14.5" x2="20" y2="20" stroke="black" stroke-width="1.8" stroke-linecap="round"/>
</svg>"##
}

pub fn keyboard_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 44 44">
  <rect x="4" y="11" width="36" height="22" rx="3" fill="none" stroke="black" stroke-width="2.4"/>
  <rect x="8" y="15" width="4" height="3" fill="black"/>
  <rect x="14" y="15" width="4" height="3" fill="black"/>
  <rect x="20" y="15" width="4" height="3" fill="black"/>
  <rect x="26" y="15" width="4" height="3" fill="black"/>
  <rect x="32" y="15" width="4" height="3" fill="black"/>
  <rect x="12" y="26" width="20" height="3" fill="black"/>
</svg>"##
}

pub fn clock_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 44 44">
  <circle cx="22" cy="22" r="16" fill="none" stroke="black" stroke-width="2.8"/>
  <line x1="22" y1="22" x2="22" y2="13" stroke="black" stroke-width="2.8" stroke-linecap="round"/>
  <line x1="22" y1="22" x2="29" y2="25" stroke="black" stroke-width="2.8" stroke-linecap="round"/>
</svg>"##
}

pub fn external_app_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <rect x="3" y="4" width="18" height="16" rx="2" fill="none" stroke="black" stroke-width="1.8"/>
  <line x1="3" y1="8.5" x2="21" y2="8.5" stroke="black" stroke-width="1.5"/>
</svg>"##
}

pub fn download_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <line x1="12" y1="4" x2="12" y2="15" stroke="black" stroke-width="2" stroke-linecap="round"/>
  <polyline points="7.5,11 12,15.8 16.5,11" fill="none" stroke="black" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M5 17.5 V19.5 H19 V17.5" fill="none" stroke="black" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"##
}

pub fn menu_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <line x1="4.5" y1="7" x2="19.5" y2="7" stroke="black" stroke-width="2" stroke-linecap="round"/>
  <line x1="4.5" y1="12" x2="19.5" y2="12" stroke="black" stroke-width="2" stroke-linecap="round"/>
  <line x1="4.5" y1="17" x2="19.5" y2="17" stroke="black" stroke-width="2" stroke-linecap="round"/>
</svg>"##
}

pub fn devtools_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <path d="M14.7 6.3a4 4 0 0 0-5.4 5.4l-5 5a1.5 1.5 0 0 0 2.1 2.1l5-5a4 4 0 0 0 5.4-5.4l-2.3 2.3-2.1-2.1z" fill="none" stroke="black" stroke-width="1.7" stroke-linejoin="round"/>
</svg>"##
}

pub fn zoom_out_icon_svg() -> &'static [u8] {
    br##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <circle cx="10" cy="10" r="6" fill="none" stroke="black" stroke-width="1.8"/>
  <line x1="14.5" y1="14.5" x2="20" y2="20" stroke="black" stroke-width="1.8" stroke-linecap="round"/>
  <line x1="7" y1="10" x2="13" y2="10" stroke="black" stroke-width="1.5"/>
</svg>"##
}
