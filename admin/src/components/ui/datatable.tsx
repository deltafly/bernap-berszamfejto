'use client';

import { ReactNode } from 'react';
import Link from 'next/link';

// ─────────────────────────────────────────────────────────────
//  DataTable — listaoldalakhoz egységes adatkezelő tábla
// ─────────────────────────────────────────────────────────────

export interface ColumnDef<T> {
  key: string;
  header: string;
  width?: string;
  align?: 'left' | 'right' | 'center';
  render: (row: T) => ReactNode;
}

export interface DataTableProps<T> {
  columns: ColumnDef<T>[];
  data: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  rowHref?: (row: T) => string;
  empty?: ReactNode;
  loading?: boolean;
}

export function DataTable<T>({
  columns,
  data,
  rowKey,
  onRowClick,
  rowHref,
  empty,
  loading,
}: DataTableProps<T>) {
  if (loading) {
    return (
      <div className="card p-8 flex items-center justify-center">
        <div className="font-mono text-xs text-text-tertiary uppercase tracking-uber-wide">
          Betöltés…
        </div>
      </div>
    );
  }

  if (data.length === 0) {
    return <div className="card p-8">{empty}</div>;
  }

  return (
    <div className="card overflow-hidden">
      <table className="w-full">
        <thead>
          <tr className="border-b border-border bg-bg-elevated">
            {columns.map((col) => (
              <th
                key={col.key}
                className={`px-4 py-3 font-mono text-[10px] font-semibold uppercase tracking-uber-wide text-text-tertiary ${
                  col.align === 'right' ? 'text-right' :
                  col.align === 'center' ? 'text-center' : 'text-left'
                }`}
                style={{ width: col.width }}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((row) => {
            const key = rowKey(row);
            const cells = columns.map((col) => (
              <td
                key={col.key}
                className={`px-4 py-3 text-sm ${
                  col.align === 'right' ? 'text-right' :
                  col.align === 'center' ? 'text-center' : 'text-left'
                }`}
              >
                {col.render(row)}
              </td>
            ));

            const className = `border-b border-border last:border-b-0 ${
              (onRowClick || rowHref) ? 'cursor-pointer hover:bg-bg-hover transition-colors' : ''
            }`;

            if (rowHref) {
              return (
                <tr
                  key={key}
                  className={className}
                  onClick={() => (window.location.href = rowHref(row))}
                >
                  {cells}
                </tr>
              );
            }

            return (
              <tr
                key={key}
                className={className}
                onClick={() => onRowClick?.(row)}
              >
                {cells}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────
//  Form helpers
// ─────────────────────────────────────────────────────────────

export function FormSection({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <section className="space-y-4 mb-8">
      <div className="border-b border-border pb-2">
        <h3 className="font-semibold text-text-primary">{title}</h3>
        {description && (
          <p className="text-xs text-text-tertiary mt-1">{description}</p>
        )}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">{children}</div>
    </section>
  );
}

export function FormField({
  label,
  required,
  error,
  hint,
  children,
  fullWidth,
}: {
  label: string;
  required?: boolean;
  error?: string;
  hint?: string;
  children: ReactNode;
  fullWidth?: boolean;
}) {
  return (
    <div className={fullWidth ? 'md:col-span-2' : ''}>
      <label className="block mb-1.5">
        <span className="font-mono text-[10px] font-semibold uppercase tracking-uber-wide text-text-secondary">
          {label}
          {required && <span className="text-danger ml-1">*</span>}
        </span>
      </label>
      {children}
      {error && (
        <p className="mt-1 text-xs text-danger">{error}</p>
      )}
      {hint && !error && (
        <p className="mt-1 text-xs text-text-tertiary">{hint}</p>
      )}
    </div>
  );
}

export function FormActions({
  children,
  align = 'right',
}: {
  children: ReactNode;
  align?: 'left' | 'right' | 'between';
}) {
  return (
    <div
      className={`flex items-center gap-3 mt-8 pt-6 border-t border-border ${
        align === 'right' ? 'justify-end' :
        align === 'between' ? 'justify-between' : 'justify-start'
      }`}
    >
      {children}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────
//  Page-fej (cím + megosztott akciók)
// ─────────────────────────────────────────────────────────────

export function PageHeader({
  title,
  subtitle,
  breadcrumbs,
  actions,
}: {
  title: string;
  subtitle?: string;
  breadcrumbs?: { label: string; href?: string }[];
  actions?: ReactNode;
}) {
  return (
    <div className="mb-8">
      {breadcrumbs && breadcrumbs.length > 0 && (
        <div className="flex items-center gap-2 mb-3 font-mono text-[11px] uppercase tracking-uber-wide text-text-tertiary">
          {breadcrumbs.map((bc, i) => (
            <span key={i} className="flex items-center gap-2">
              {i > 0 && <span>›</span>}
              {bc.href ? (
                <Link href={bc.href} className="hover:text-text-primary transition-colors">
                  {bc.label}
                </Link>
              ) : (
                <span>{bc.label}</span>
              )}
            </span>
          ))}
        </div>
      )}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">{title}</h1>
          {subtitle && (
            <p className="text-sm text-text-secondary mt-1">{subtitle}</p>
          )}
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────
//  Tabs (pl. dolgozó adatlapon több fül)
// ─────────────────────────────────────────────────────────────

export interface TabDef {
  key: string;
  label: string;
  count?: number;
}

export function Tabs({
  tabs,
  active,
  onChange,
}: {
  tabs: TabDef[];
  active: string;
  onChange: (key: string) => void;
}) {
  return (
    <div className="flex border-b border-border mb-6">
      {tabs.map((tab) => (
        <button
          key={tab.key}
          onClick={() => onChange(tab.key)}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
            active === tab.key
              ? 'border-accent text-text-primary'
              : 'border-transparent text-text-secondary hover:text-text-primary'
          }`}
        >
          {tab.label}
          {tab.count !== undefined && (
            <span className="ml-2 px-1.5 py-0.5 text-[10px] font-mono bg-bg-elevated rounded">
              {tab.count}
            </span>
          )}
        </button>
      ))}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────
//  Filter bar (lista oldalakhoz)
// ─────────────────────────────────────────────────────────────

export function FilterBar({ children }: { children: ReactNode }) {
  return (
    <div className="card p-4 mb-4 flex items-center gap-3 flex-wrap">
      {children}
    </div>
  );
}
