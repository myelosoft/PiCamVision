// Language switch (TH / EN), remembered per browser; default from the browser language.
(function () {
  var saved = null;
  try { saved = localStorage.getItem("pcv-lang"); } catch (e) {}
  var lang = saved || ((navigator.language || "").toLowerCase().indexOf("th") === 0 ? "th" : "en");
  setLang(lang);
})();

function setLang(lang) {
  document.body.classList.remove("lang-th", "lang-en");
  document.body.classList.add("lang-" + lang);
  document.documentElement.lang = lang;
  var b = document.getElementById("langbtn");
  if (b) b.textContent = lang === "th" ? "EN" : "ไทย";
  try { localStorage.setItem("pcv-lang", lang); } catch (e) {}
}

function toggleLang() {
  setLang(document.body.classList.contains("lang-th") ? "en" : "th");
}

function copyCite(btn) {
  var t = document.getElementById("cite").innerText;
  var done = function () { btn.textContent = "Copied ✓"; setTimeout(function () { btn.textContent = "Copy"; }, 1500); };
  if (navigator.clipboard) navigator.clipboard.writeText(t).then(done, done); else done();
}

document.querySelectorAll(".nav .links a").forEach(function (a) {
  a.addEventListener("click", function () { document.querySelector(".nav .links").classList.remove("open"); });
});
