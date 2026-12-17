/**
 * 统一 1.5px 线宽的极简线性 SVG 图标集（彻底取代 Emoji 与花哨符号）。
 */

const base = (body, size = 14) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`

export const icons = {
  play: (s = 13) => base('<polygon points="4.5 3 13 8 4.5 13 4.5 3" fill="currentColor" stroke="none"/>', s),
  step: (s = 13) => base('<path d="M3 8h9"/><path d="M8.5 4L12.5 8l-4 4"/>', s),
  undo: (s = 13) => base('<path d="M4.5 6.5H10a3 3 0 1 1 0 6H7.5"/><path d="M6.5 4L4 6.5 6.5 9"/>', s),
  refresh: (s = 13) => base('<path d="M13 8a5 5 0 1 1-1.4-3.5"/><path d="M13 3.2v2.6h-2.6"/>', s),
  shield: (s = 13) => base('<path d="M8 2.2L13 4.2v3.6c0 3.1-2.1 5.1-5 6-2.9-.9-5-2.9-5-6V4.2L8 2.2z"/>', s),
  slash: (s = 13) => base('<circle cx="8" cy="8" r="5.5"/><path d="M4.2 4.2l7.6 7.6"/>', s),
  check: (s = 13) => base('<path d="M3.5 8.5l3 3 6-6.5"/>', s),
  alert: (s = 13) => base('<path d="M8 3v5.5"/><circle cx="8" cy="11.8" r="0.6" fill="currentColor" stroke="none"/>', s),
  columns: (s = 13) => base('<rect x="2.2" y="3" width="11.6" height="10" rx="1.2"/><path d="M8 3v10"/>', s),
  page: (s = 13) => base('<path d="M4.2 2.2h5.2L12.5 5.3v8.5H4.2z"/><path d="M9.4 2.2v3.1h3.1"/>', s),
  close: (s = 14) => base('<path d="M4 4l8 8"/><path d="M12 4l-8 8"/>', s),
  chevron: (s = 12) => base('<path d="M4.5 6.5L8 10l3.5-3.5"/>', s),
  plus: (s = 13) => base('<path d="M8 3.2v9.6"/><path d="M3.2 8h9.6"/>', s),
  upload: (s = 14) => base('<path d="M8 10.5V3.5"/><path d="M5 6.2L8 3.2l3 3"/><path d="M3 11.2v1.3a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1v-1.3"/>', s),
  download: (s = 13) => base('<path d="M8 3.2v7.2"/><path d="M5.2 7.8L8 10.6l2.8-2.8"/><path d="M3 12.6h10"/>', s),
  edit: (s = 13) => base('<path d="M10.8 2.8l2.4 2.4-7.4 7.4-3 .6.6-3 7.4-7.4z"/>', s),
  trash: (s = 13) => base('<path d="M3.2 4.5h9.6"/><path d="M6 4.5V3.2h4v1.3"/><path d="M4.5 4.5l.6 8.3h5.8l.6-8.3"/>', s),
  book: (s = 13) => base('<path d="M3.2 3.2h3.6a2 2 0 0 1 2 2v7.6a1.6 1.6 0 0 0-1.6-1.6H3.2V3.2z"/><path d="M12.8 3.2H9.2a2 2 0 0 0-2 2v7.6a1.6 1.6 0 0 1 1.6-1.6h4V3.2z"/>', s),
  stop: (s = 12) => base('<rect x="3.5" y="3.5" width="9" height="9" rx="1" fill="currentColor" stroke="none"/>', s),
  folder: (s = 13) => base('<path d="M2.5 4.2h4l1.3 1.5h5.7v6.8h-11z"/>', s),
  radio: (s = 13) => base('<circle cx="8" cy="8" r="1.5" fill="currentColor" stroke="none"/><path d="M5 11a4.2 4.2 0 0 1 0-6"/><path d="M11 5a4.2 4.2 0 0 1 0 6"/>', s),
  send: (s = 13) => base('<path d="M2.5 8l11-5-3.2 10.5-2.6-3.7L2.5 8z"/><path d="M7.7 9.8L13.5 3"/>', s),
  chat: (s = 13) => base('<path d="M3 4.2h10v7.2H6.5L3 13.8V4.2z"/>', s),
}
