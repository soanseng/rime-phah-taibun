// 文章列表照標籤篩：?tag=X 會當分享；無 JS 就全部列出來。
$(() => {
  const $filters = $(".art-filter");
  const $items = $(".art-item");
  const $empty = $(".art-empty");

  const show = (tag) => {
    $filters.each((_, el) => {
      $(el).attr("aria-current", String($(el).data("tag") === tag));
    });
    let shown = 0;
    $items.each((_, el) => {
      const hit = !tag || String($(el).data("tags")).split(" ").includes(tag);
      el.hidden = !hit;
      if (hit) shown += 1;
    });
    $empty.prop("hidden", shown > 0);
  };

  $filters.on("click", (e) => {
    e.preventDefault();
    const tag = String($(e.currentTarget).data("tag"));
    const url = new URL(location.href);
    if (tag) url.searchParams.set("tag", tag);
    else url.searchParams.delete("tag");
    history.pushState({ tag }, "", url);
    show(tag);
  });

  const fromUrl = () => new URL(location.href).searchParams.get("tag") ?? "";
  $(window).on("popstate", () => show(fromUrl()));
  show(fromUrl());
});
