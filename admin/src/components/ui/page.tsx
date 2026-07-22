'use client';

import type { ReactNode } from 'react';

/* ─── Page header ──────────────────────────────────────────────────────── */

interface PageHeaderProps {
  title: string;
  description?: string;
  breadcrumb?: string;
  actions?: ReactNode;
}

export function PageHeader({ title, description, breadcrumb, actions }: PageHeaderProps) {
  return (
    <div className="mb-6 flex items-start justify-between gap-4 flex-wrap">
      <div>
        {breadcrumb && <div className="eyebrow mb-1">{breadcrumb}</div>}
        <h1 className="text-2xl font-bold text-text-primary tracking-tight">{title}</h1>
        {description && <p className="text-sm text-text-secondary mt-1 max-w-2xl">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
    </div>
  );
}


/* ─── DataTable — táblázat oszlop-definícióval ─────────────────────────── */

export interface Column<T> {
  key: string;
  header: string;
  cell: (row: T) => ReactNode;
  align?: 'left' | 'center' | 'right';
  width?: string;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  emptyMessage?: string;
}

export function DataTable<T>({ columns, rows, rowKey, onRowClick, emptyMessage = 'Nincs adat' }: DataTableProps<T>) {
  if (rows.length === 0) {
    return (
      <div className="bg-bg-card border border-border rounded-lg p-12 text-center">
        <div className="text-text-tertiary text-sm">{emptyMessage}</div>
      </div>
    );
  }

  return (
    <div className="bg-bg-card border border-border rounded-lg overflow-hidden">
      <table className="w-full">
        <thead>
          <tr className="border-b border-border bg-bg-elevated">
            {columns.map((col) => (
              <th
                key={col.key}
                className={`px-4 py-3 text-xs font-semibold uppercase tracking-wider text-text-tertiary text-${col.align ?? 'left'}`}
                style={col.width ? { width: col.width } : undefined}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              className={`border-b border-border/50 last:border-b-0 ${onRowClick ? 'cursor-pointer hover:bg-bg-hover' : ''} transition-colors`}
            >
              {columns.map((col) => (
                <td
                  key={col.key}
                  className={`px-4 py-3 text-sm text-${col.align ?? 'left'}`}
                >
                  {col.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}


/* ─── Filter bar ───────────────────────────────────────────────────────── */

export function FilterBar({ children }: { children: ReactNode }) {
  return (
    <div className="bg-bg-elevated border border-border rounded-lg p-3 mb-4 flex items-center gap-3 flex-wrap">
      {children}
    </div>
  );
}
