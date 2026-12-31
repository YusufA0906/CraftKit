// Additional pixel icons for the catalog, using the site's 12 by 12 grid.
const pluginIcons = {
  wing: ["#a5c9ef", "#f1faff", ".........WWW/......WWWWWB/....WWWWBB../...WWWWBBBB./..WWWWBBB.../.WWWWBBBBB../.WWWBBBB..../.WWBBBBB..../.WBBBB....../.BBB......../BB........../B..........."],
  sword: ["#48dfd5", "#e1ffff", ".........BBB/........BWWB/.......BWWWB/......BWWBB./.....BWWBB../....BWWBB.../.B.BWWBB..../.BBBBBB...../..BBBB....../.WW.BBB...../WW....B...../W..........."],
  vortex: ["#975af4", "#e7ccff", "....WWWW..../..WWWBBBBB../.WWBB...BBB./.WBB......B./WBB........B/WB.........B/W.........BB/W........BBB/.B......BBB./.BBB...BBB../..BBBBBBB.../....BBB....."],
  dragon: ["#8955cc", "#fbadff", "B..........B/BB........BB/BBB..BB..BBB/BBBBBBBBBBBB/.BBBBBBBBBB./..BWWBBWWB../..BBBBBBBB../...BBBBBB.../...B.BB.B.../...BBBBBB..../....W..W..../............"],
  shield: ["#428be8", "#afe4ff", "....WWWW..../.WWWWWWWWWW./.WBBBBBBBBW./.WBBBBBBBBW./.WBBBBBBBBW./.WBBBBBBBBW./.WBBBBBBBBW./..WBBBBBBW../..WWBBBBWW../...WWBBWW.../....WWWW..../.....WW....."],
  flip: ["#6da0f8", "#dceaff", "...W......../..WWW......./.WWWWW....../WWWWWWW.BB../..WWW...BB../..WWW...BB../..WWW...BB../..WWW...BB../..WWW.BBBBBB/.......BBBB./........BB../............"],
  rain: ["#ff7939", "#ffde65", "..BB....BB../..BB....BB../.BWWB..BWWB./.BWWB..BWWB./..BB....BB../............/.....BB...../.....BB...../....BBBB..../....BWWB..../....BWWB..../.....BB....."],
  fire: ["#ff6238", "#ffe052", "......B...../.....BBB..../.....BBB..../..B.BBBB..B./..BBBBBBB.B./.BBBBWBBBBB./.BBBWWWBBBB./.BBBWWWWBBB./.BBWWWWWBBB./..BWWWWWWB../...BWWWWB.../....BBBB...."],
  bolt: ["#ffac27", "#ffed73", "......WWWW../.....WWWW.../....WWWW..../...WWWW...../..WWWWWWWWW./.WWWWWWWWB../.BBBBWWWB.../....WWWB..../...WWWB...../...WWB....../..WB......../.B.........."],
  twister: ["#7890be", "#d8e5fc", "WWWWWWWWWWWW/.BBBBBBBBBB./............/..WWWWWWWWW./...BBBBBBB../............/...WWWWWW.../....BBBB..../............/....WWW...../....BB....../...B........"],
};
for (const [name, [base, light, grid]] of Object.entries(pluginIcons)) {
  ICONS[name] = { p: { B: base, W: light }, g: grid.split("/") };
}
ICONS.zombie = { ...ICONS.head, p: { ...ICONS.head.p, h: "#376031", s: "#63964c", S: "#44753c" } };
drawIcons(document.querySelector(".plugin-list"));

const query = document.getElementById("query");
const category = document.getElementById("category");
const reset = document.getElementById("reset");
const rows = [...document.querySelectorAll(".plugin-list li")].map(row => ({
  row,
  text: (row.textContent + " " + row.querySelector("a").pathname.split("/").pop()).toLowerCase(),
}));

function filterPlugins() {
  const terms = query.value.toLowerCase().trim().split(/\s+/);
  let count = 0;
  for (const { row, text } of rows) {
    row.hidden = (category.value !== "" && category.value !== row.dataset.category)
      || !terms.every(term => text.includes(term));
    if (!row.hidden) count++;
  }
  document.getElementById("count").textContent = count === rows.length
    ? count + " plugins" : count + " of " + rows.length + " plugins";
  document.getElementById("empty").hidden = count !== 0;
  reset.hidden = !category.value && !query.value;
}
query.addEventListener("input", filterPlugins);
category.addEventListener("change", filterPlugins);
reset.addEventListener("click", () => {
  query.value = category.value = "";
  filterPlugins();
  query.focus();
});
window.addEventListener("pageshow", filterPlugins);
