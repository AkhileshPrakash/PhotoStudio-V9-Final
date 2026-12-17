import React from 'react';
import {
  Home,
  Image,
  Video,
  Clock,
  FolderKanban,
  Users,
  Heart,
  Folder,
  ScanFace,
  ListChecks,
  Gauge,
  Cpu,
  Smartphone,
  GlobeLock,
  Sliders,
  CopyCheck,
  Activity,
  Trash2,
  HardDrive,
  Lock,
  ArrowUpDown,
  Settings,
  HelpCircle,
  PanelLeftClose,
  PanelLeftOpen,
  Pin,
  Film,
} from 'lucide-react';
import { ModuleConfig, NavSection } from '../types';

interface SidebarProps {
  current: NavSection;
  collapsed: boolean;
  modules: ModuleConfig[];
  onToggleCollapse: () => void;
  onSelect: (section: NavSection) => void;
  badges?: Partial<Record<NavSection, number>>;
}

const ICONS: Record<NavSection, React.ComponentType<{ size?: number }>> = {
  Home,
  Photos: Image,
  Videos: Video,
  Timeline: Clock,
  Albums: FolderKanban,
  People: Users,
  Favourites: Heart,
  Folders: Folder,
  'AI Face': ScanFace,
  'Task Manager': ListChecks,
  'Operations Center': Gauge,
  'Connected Devices': Cpu,
  'Mobile Devices': Smartphone,
  'Online Task Manager': GlobeLock,
  'Video to Picture': Film,
  Editor: Sliders,
  Duplicates: CopyCheck,
  'Media Health': Activity,
  Trash: Trash2,
  Storage: HardDrive,
  'Private Album': Lock,
  Sorting: ArrowUpDown,
  Settings,
  Help: HelpCircle,
};

const GROUPS: ModuleConfig['group'][] = ['LIBRARY', 'AI & ECOSYSTEM', 'TOOLS', 'MANAGEMENT'];

export const Sidebar: React.FC<SidebarProps> = ({
  current,
  collapsed,
  modules,
  onToggleCollapse,
  onSelect,
  badges = {},
}) => {
  const enabledSorted = [...modules]
    .filter((m) => m.enabled)
    .sort((a, b) => a.order - b.order);

  return (
    <aside className="p-2.5 h-full shrink-0 select-none flex">
      <div
        style={{
          width: collapsed ? 68 : 244,
          borderRadius: 22,
        }}
        className="ps-glass flex flex-col h-full transition-[width] duration-200 overflow-hidden"
      >
        {/* Brand header */}
        <div
          className="flex items-center justify-between px-3 py-3 border-b"
          style={{ borderColor: 'var(--border)' }}
        >
          {!collapsed && (
            <div className="flex items-center gap-2.5 min-w-0">
              <div
                className="ps-icon-circle font-extrabold text-[13px]"
                style={{ backgroundColor: 'var(--accent)', color: 'var(--accent-text)' }}
              >
                PS
              </div>
              <div className="min-w-0">
                <div className="font-bold text-[14px] tracking-tight truncate">PhotoStudio</div>
                <div className="text-[10.5px] font-medium" style={{ color: 'var(--text-muted)' }}>
                  V9 Desktop · RC2 Parity
                </div>
              </div>
            </div>
          )}
          <button
            onClick={onToggleCollapse}
            title={collapsed ? 'Expand Navigation' : 'Collapse Navigation'}
            aria-label="Toggle Navigation Sidebar"
            className="ps-icon-circle cursor-pointer border transition-colors"
            style={{
              backgroundColor: 'var(--bg-elevated)',
              color: 'var(--text-secondary)',
              borderColor: 'var(--border)',
              margin: collapsed ? '0 auto' : undefined,
            }}
          >
            {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </button>
        </div>

        {/* Scrollable nav groups */}
        <nav className="flex-1 overflow-y-auto px-2 py-2.5 space-y-3.5" aria-label="Primary Navigation">
          {GROUPS.map((group) => {
            const items = enabledSorted.filter((m) => m.group === group);
            if (items.length === 0) return null;
            return (
              <div key={group} className="space-y-1">
                {!collapsed && (
                  <div
                    className="px-3 pb-0.5 text-[10px] font-bold tracking-widest uppercase"
                    style={{ color: 'var(--text-muted)' }}
                  >
                    {group}
                  </div>
                )}
                {items.map((mod) => {
                  const Icon = ICONS[mod.id] || Home;
                  const active = current === mod.id;
                  const badge = badges[mod.id];

                  return (
                    <button
                      key={mod.id}
                      onClick={() => onSelect(mod.id)}
                      title={mod.label}
                      aria-current={active ? 'page' : undefined}
                      className={`w-full flex items-center gap-2.5 cursor-pointer transition-all ${
                        collapsed ? 'justify-center p-1.5 rounded-full' : 'px-2 py-1.5 rounded-full'
                      }`}
                      style={{
                        backgroundColor: active ? 'var(--accent)' : 'transparent',
                        color: active ? 'var(--accent-text)' : 'var(--text-secondary)',
                        fontWeight: active ? 700 : 500,
                      }}
                    >
                      <span
                        className="ps-icon-circle !w-7 !h-7"
                        style={{
                          backgroundColor: active
                            ? 'rgba(13, 21, 16, 0.14)'
                            : 'var(--bg-elevated)',
                          color: active ? 'var(--accent-text)' : 'var(--text-primary)',
                        }}
                      >
                        <Icon size={15} />
                      </span>
                      {!collapsed && (
                        <>
                          <span className="truncate flex-1 text-left text-[12.5px]">{mod.label}</span>
                          {mod.pinned && !active && (
                            <Pin size={10} style={{ color: 'var(--text-muted)', opacity: 0.7 }} />
                          )}
                          {badge !== undefined && badge > 0 && (
                            <span
                              className="text-[10.5px] font-bold px-2 py-0.5 rounded-full"
                              style={{
                                backgroundColor: active ? 'rgba(13,21,16,0.2)' : 'var(--bg-elevated)',
                                color: active ? 'var(--accent-text)' : 'var(--accent-ink)',
                              }}
                            >
                              {badge}
                            </span>
                          )}
                        </>
                      )}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </nav>
      </div>
    </aside>
  );
};
