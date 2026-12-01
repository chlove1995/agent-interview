<script setup>
defineProps({ name: String, size: { type: [Number, String], default: 24 } })
const paths = {
  home: 'm3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z',
  book: 'M12 5v16M12 5C8 2 4 3 2 4v15c3-1 7-1 10 2 3-3 7-3 10-2V4c-2-1-6-2-10 1Z',
  plus: 'M12 5v14M5 12h14',
  folder: 'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z',
  user: 'M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2ZM16 6a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
  search: 'M21 21l-5-5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0Z',
  filter: 'M4 6h7m6 0h3M4 12h2m6 0h8M4 18h10m6 0h0M14 3v6M9 9v6M17 15v6',
  grid: 'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z',
  flame: 'M13 2c1 6-5 6-3 10 1-1 3-2 4-5 6 5 7 9 4 13-3 4-10 3-12-1-3-5 2-9 3-12 0 3 1 4 2 5 3-3 3-6 2-10Z',
  file: 'M6 2h9l4 4v16H5V2ZM14 2v5h5M8 11h8M8 15h8M8 19h5',
  layers: 'm12 2 10 6-10 6L2 8Zm-9 11 9 5 9-5M3 18l9 5 9-5',
  star: 'm12 2 3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1Z',
  bulb: 'M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2Z',
  edit: 'M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z',
  left: 'm15 5-7 7 7 7', right: 'm9 5 7 7-7 7', check: 'm5 12 4 4L20 5',
  close: 'm6 6 12 12M6 18 18 6', copy: 'M9 8h12v13H9ZM15 8V3H3v13h6',
  trash: 'M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5',
  moon: 'M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z',
  spark: 'm12 2 3 7 7 3-7 3-3 7-3-7-7-3 7-3Z',
}
</script>
<template><svg :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name] || paths.spark" /></svg></template>
