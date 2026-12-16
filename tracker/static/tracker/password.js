/* Live password checklist: each rule gets a green tick as it is met. The server checks the same rules again. */
(function () {
  var box = document.querySelector("input[type=password][name=password1], input[type=password][name=new_password1]");
  if (!box) return;
  var form = box.form, names = form.querySelectorAll("input[name=username]");
  var rules = [
    ["At least 8 characters", function (v) { return v.length >= 8; }],
    ["Not only numbers", function (v) { return v.length > 0 && !/^\d+$/.test(v); }],
    ["A mix of letters and numbers", function (v) { return /[A-Za-z]/.test(v) && /\d/.test(v); }],
    ["Not an easy password like 12345678 or password", function (v) {
       return v.length > 0 && !/^(password|12345678|123456789|qwerty|11111111|abc12345)/i.test(v); }]
  ];
  var ul = document.createElement("ul"); ul.className = "list-unstyled small mt-2 mb-0"; ul.setAttribute("aria-live", "polite");
  var items = rules.map(function (r) { var li = document.createElement("li"); ul.appendChild(li); return li; });
  box.parentNode.appendChild(ul);
  function paint() {
    rules.forEach(function (r, i) {
      var ok = r[1](box.value);
      items[i].innerHTML = '<i class="bi ' + (ok ? "bi-check-circle-fill text-success" : "bi-circle text-muted") + ' me-1"></i>' + r[0];
    });
  }
  box.addEventListener("input", paint); paint();
})();
