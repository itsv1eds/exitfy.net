function fit() {
  document.querySelector("iframe").style.transform =
    "translate(-50%,-50%) scale(" +
    Math.min(1, (innerWidth * 0.94) / 1512, (innerHeight * 0.94) / 945) +
    ")";
}
window.onresize = fit;
fit();
