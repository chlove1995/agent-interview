<script setup>
import {
  House, BookOpen, Plus, Folder, UserRound, Search, SlidersHorizontal,
  LayoutGrid, Flame, FileText, Layers, Star, Lightbulb, PencilLine, NotebookText,
  ChevronLeft, ChevronRight, Check, X, Copy, Trash2, Moon, Sparkles, History, Share2, Clock, CircleCheck, RefreshCw, Maximize2,
} from '@lucide/vue'

defineProps({ name: String, size: { type: [Number, String], default: 24 } })
const icons = {
  home: House, book: BookOpen, plus: Plus, folder: Folder, user: UserRound,
  search: Search, filter: SlidersHorizontal, grid: LayoutGrid, flame: Flame,
  file: FileText, layers: Layers, star: Star, bulb: Lightbulb, edit: PencilLine, note: NotebookText,
  left: ChevronLeft, right: ChevronRight, check: Check, close: X,
  copy: Copy, trash: Trash2, moon: Moon, spark: Sparkles, history: History, share: Share2, clock: Clock, circleCheck: CircleCheck, refresh: RefreshCw, maximize: Maximize2,
}
</script>

<template>
  <component :is="icons[name] || Sparkles" :size="size" :stroke-width="1.8" aria-hidden="true" focusable="false" />
</template>
