// composables/useIcon.ts — 图标名到 Lucide 组件的解析器
import type { Component } from 'vue'
import {
  Monitor, Cloud, Image, Film, Puzzle, FileText, Palette,
  Ruler, Microscope, HardDrive, Wand2,
  Inbox, Braces, Atom, BookOpen, Lightbulb, Settings2, Sparkles, MapPin,
  Server, FolderOpen, Layout, Settings, Sliders,
  Wrench, Bug, SkipForward, HeartPulse, Gamepad2, Music,
  Clapperboard, Theater, MessageCircle,
  Pencil, Shirt, Activity,
  Save, Search, Rocket, Loader, User, Target,
  RefreshCw, TrendingDown, BarChart, Clipboard,
  Package, Plug, Store, Key, File, Folder,
  ChevronDown, ChevronRight, Minus, Plus,
} from '@/components/icons'

const ICON_MAP: Record<string, Component> = {
  Monitor, Cloud, Image, Film, Puzzle, FileText, Palette,
  Ruler, Microscope, HardDrive, Wand2,
  Inbox, Braces, Atom, BookOpen, Lightbulb, Settings2, Sparkles, MapPin,
  Server, FolderOpen, Layout, Settings, Sliders,
  Wrench, Bug, SkipForward, HeartPulse, Gamepad2, Music,
  Clapperboard, Theater, MessageCircle,
  Pencil, Shirt, Activity,
  Save, Search, Rocket, Loader, User, Target,
  RefreshCw, TrendingDown, BarChart, Clipboard,
  Package, Plug, Store, Key, File, Folder,
  ChevronDown, ChevronRight, Minus, Plus,
}

export function resolveIcon(name: string): Component | null {
  return ICON_MAP[name] || null
}

export function useIcon() {
  return { resolveIcon, ICON_MAP }
}
