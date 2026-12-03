/*__BOOT__*/
(function(){
  var t = "paper";
  try {
    var s = localStorage.getItem("edson-theme");
    if (s === "dark" || s === "paper") t = s;
  } catch (e) {}
  document.documentElement.setAttribute("data-theme", t);
})();
/*__RUNTIME__*/
(function(){
  var KEY = "edson-theme";
  function current(){
    return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "paper";
  }
  function paint(){
    var t = current();
    var nodes = document.querySelectorAll(".theme-switch button");
    for (var i = 0; i < nodes.length; i++) {
      nodes[i].setAttribute("aria-pressed", nodes[i].getAttribute("data-theme") === t ? "true" : "false");
    }
  }
  function apply(t, persist){
    if (t !== "dark" && t !== "paper") t = "paper";
    document.documentElement.setAttribute("data-theme", t);
    if (persist) { try { localStorage.setItem(KEY, t); } catch (e) {} }
    paint();
    var frames = document.querySelectorAll("iframe");
    for (var i = 0; i < frames.length; i++) {
      try {
        var doc = frames[i].contentDocument;
        if (!doc) continue;
        doc.documentElement.setAttribute("data-theme", t);
        frames[i].contentWindow.dispatchEvent(new Event("edson-theme"));
      } catch (e) {}
    }
    document.dispatchEvent(new Event("edson-theme"));
  }
  document.addEventListener("click", function(e){
    var b = e.target && e.target.closest ? e.target.closest(".theme-switch button") : null;
    if (!b) return;
    apply(b.getAttribute("data-theme"), true);
  });
  window.addEventListener("storage", function(e){
    if (e.key === KEY && (e.newValue === "dark" || e.newValue === "paper")) apply(e.newValue, false);
  });
  paint();
})();
