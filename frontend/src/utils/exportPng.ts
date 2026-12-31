import { toPng } from 'html-to-image'

/**
 * Capture a DOM node (table, card, or Recharts SVG container) as a crisp
 * high-DPI PNG suitable for research papers (3× pixel ratio, white background).
 *
 * Any element carrying `data-export-ignore="true"` (such as export buttons)
 * is excluded from the rendered image.
 */
export async function exportElementAsPng(
  element: HTMLElement,
  filename: string,
  options?: { pixelRatio?: number; backgroundColor?: string },
): Promise<void> {
  const safeName = filename
    .toLowerCase()
    .replace(/[^a-z0-9-_]+/g, '_')
    .replace(/^_+|_+$/g, '')

  // Temporarily expand horizontally scrollable wrappers so wide tables are never clipped.
  const scrollContainers = Array.from(element.querySelectorAll<HTMLElement>('.overflow-x-auto'))
  const savedStyles = scrollContainers.map((el) => ({
    el,
    overflow: el.style.overflow,
    overflowX: el.style.overflowX,
  }))
  const prevWidth = element.style.width
  const prevMaxWidth = element.style.maxWidth

  let maxNeededWidth = element.offsetWidth
  for (const el of scrollContainers) {
    if (el.scrollWidth > el.clientWidth) {
      const paddingAllowance = element.offsetWidth - el.clientWidth
      maxNeededWidth = Math.max(maxNeededWidth, el.scrollWidth + paddingAllowance + 4)
    }
    el.style.overflow = 'visible'
    el.style.overflowX = 'visible'
  }
  if (maxNeededWidth > element.offsetWidth) {
    element.style.width = `${maxNeededWidth}px`
    element.style.maxWidth = 'none'
  }

  let dataUrl: string
  try {
    dataUrl = await toPng(element, {
      cacheBust: true,
      pixelRatio: options?.pixelRatio ?? 3,
      backgroundColor: options?.backgroundColor ?? '#FFFFFF',
      filter: (node) => {
        if (node instanceof HTMLElement && node.dataset.exportIgnore === 'true') {
          return false
        }
        return true
      },
      style: {
        boxShadow: 'none',
      },
    })
  } finally {
    element.style.width = prevWidth
    element.style.maxWidth = prevMaxWidth
    for (const s of savedStyles) {
      s.el.style.overflow = s.overflow
      s.el.style.overflowX = s.overflowX
    }
  }

  const link = document.createElement('a')
  link.download = safeName.endsWith('.png') ? safeName : `${safeName}.png`
  link.href = dataUrl
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
}
