// Each matching element gets its own viewer.
const lightbox = new PhotoSwipeLightbox({
  gallery: ".wrapup-gallery, .wrapup-lightbox",
  children: "a[data-pswp-width]",
  pswpModule: PhotoSwipe,
  showHideAnimationType: "fade",
  bgOpacity: 0.95,
  // Images opened below their full size carry data-zoom, the zoom level that shows them at full size.
  secondaryZoomLevel: (zoomLevel) =>
    Number(zoomLevel.itemData.element?.dataset.zoom) || Math.min(1, zoomLevel.fit * 3),
  // Keep the toolbar and caption off the image, except on short screens like a phone held sideways.
  paddingFn: (viewportSize) => {
    const vertical = viewportSize.y >= 600;
    const side = viewportSize.x >= 768 ? 24 : 0;
    return { top: vertical ? 60 : 0, bottom: vertical ? 64 : 0, left: side, right: side };
  },
});

// Each group shows one stack; open it at the group's first image so its sketches play forward.
lightbox.addFilter("clickedIndex", (clickedIndex, e) => {
  const group = e.target.closest(".gallery-group");
  if (clickedIndex < 0 || !group) return clickedIndex;
  const links = [...group.closest(".wrapup-gallery").querySelectorAll("a[data-pswp-width]")];
  return links.indexOf(group.querySelector("a[data-pswp-width]"));
});

// Open the image's AVIF from data-avif if the browser chose AVIF for the thumbnails it has loaded.
const canShowAvif = () =>
  [...document.querySelectorAll(".wrapup-gallery picture img, .wrapup-lightbox picture img")].some((img) =>
    new URL(img.currentSrc || "about:blank").pathname.endsWith(".avif"),
  );
lightbox.addFilter("itemData", (itemData) => {
  const avif = itemData.element?.dataset.avif;
  if (avif && canShowAvif()) itemData.src = avif;
  return itemData;
});

lightbox.on("uiRegister", () => {
  lightbox.pswp.ui.registerElement({
    name: "wrapup-caption",
    appendTo: "root",
    onInit: (el, pswp) => {
      pswp.on("change", () => {
        el.textContent = pswp.currSlide?.data.element?.dataset.caption ?? "";
      });
    },
  });
});

lightbox.init();
