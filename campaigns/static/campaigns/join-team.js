"use strict";

const code = window.location.hash.slice(1);
if (/^[a-zA-Z0-9_-]{43}$/.test(code)) {
  document.querySelector("#id_code").value = code;
  history.replaceState(null, "", window.location.pathname);
}
