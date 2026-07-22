/**
 * Form validation helper.
 *
 * Egyszerű, rules-alapú mező-validátor. Példa használat:
 *
 *   const errors = validateForm(formData, {
 *     name: [required('Név kötelező'), maxLength(200)],
 *     tax_number: [required(), pattern(/^\d{8}-\d-\d{2}$/, 'Helytelen adószám-formátum')],
 *     email: [emailFormat()],
 *   });
 *
 *   if (Object.keys(errors).length) {
 *     // mező alatt megjelenítjük
 *   }
 */

export type FieldError = string;
export type FormErrors<T> = Partial<Record<keyof T, FieldError>>;

export type ValidationRule<V = unknown> = (value: V) => string | undefined;

export function required(message = 'Kötelező mező'): ValidationRule {
  return (value) => {
    if (value === undefined || value === null) return message;
    if (typeof value === 'string' && value.trim() === '') return message;
    if (Array.isArray(value) && value.length === 0) return message;
    return undefined;
  };
}

export function minLength(min: number, message?: string): ValidationRule<string | undefined | null> {
  return (value) => {
    if (!value) return undefined;
    if (typeof value !== 'string') return undefined;
    if (value.length < min) return message ?? `Legalább ${min} karakter szükséges`;
    return undefined;
  };
}

export function maxLength(max: number, message?: string): ValidationRule<string | undefined | null> {
  return (value) => {
    if (!value) return undefined;
    if (typeof value !== 'string') return undefined;
    if (value.length > max) return message ?? `Legfeljebb ${max} karakter megengedett`;
    return undefined;
  };
}

export function pattern(regex: RegExp, message: string): ValidationRule<string | undefined | null> {
  return (value) => {
    if (!value) return undefined;
    if (typeof value !== 'string') return undefined;
    if (!regex.test(value)) return message;
    return undefined;
  };
}

export function emailFormat(message = 'Érvénytelen email-cím'): ValidationRule<string | undefined | null> {
  return pattern(/^[^\s@]+@[^\s@]+\.[^\s@]+$/, message);
}

/**
 * Magyar adószám: 12345678-2-10 vagy 12345678-1-43 formátum.
 * Backend ellenőrzi a check-digit-et, mi csak az alak-érvényességet.
 */
export function hungarianTaxNumber(
  message = 'Érvénytelen adószám-formátum (pl. 12345678-2-10)'
): ValidationRule<string | undefined | null> {
  return pattern(/^\d{8}-\d-\d{2}$/, message);
}

/**
 * Magyar bankszámlaszám: 24 számjegy, csoportonként kötőjellel.
 */
export function hungarianBankAccount(
  message = 'Érvénytelen bankszámlaszám (pl. 12345678-12345678-12345678)'
): ValidationRule<string | undefined | null> {
  return pattern(/^\d{8}-\d{8}(-\d{8})?$/, message);
}

export function isPositiveNumber(message = 'Pozitív szám szükséges'): ValidationRule {
  return (value) => {
    if (value === undefined || value === null || value === '') return undefined;
    const n = Number(value);
    if (isNaN(n) || n <= 0) return message;
    return undefined;
  };
}

/* ─── Auto-formázás (input-maszk) ──────────────────────────────────────────
 * Beíráskor / beillesztéskor automatikusan a helyes csoporthatárokra teszi a
 * kötőjeleket. A bevitelt számjegyekre szűkíti, majd újra-csoportosít — így
 * mindegy, hogy a felhasználó kötőjellel vagy anélkül illeszti be az értéket.
 */

/** Számjegyekre szűr, `maxDigits`-ig vág, és a `breaks` kumulatív pozícióknál
 *  (az adott számú számjegy UTÁN) kötőjelet tesz. Kötőjel csak akkor jelenik
 *  meg, ha a felhasználó már túllépte az adott határt — gépelés közben nem ugrik elő. */
function groupDigits(raw: string, breaks: number[], maxDigits: number): string {
  const digits = raw.replace(/\D/g, '').slice(0, maxDigits);
  let out = '';
  let prev = 0;
  for (const b of breaks) {
    if (digits.length > b) {
      out += digits.slice(prev, b) + '-';
      prev = b;
    } else {
      break;
    }
  }
  return out + digits.slice(prev);
}

/** Magyar adószám maszk: 8-1-2 (pl. 12345678-2-43). */
export function formatHungarianTaxNumber(raw: string): string {
  return groupDigits(raw, [8, 9], 11);
}

/** Cégjegyzékszám maszk: 2-2-6 (pl. 01-09-123456). */
export function formatCompanyRegistryNumber(raw: string): string {
  return groupDigits(raw, [2, 4], 10);
}

/** Magyar bankszámlaszám maszk: 8-8-8 (16 vagy 24 számjegy, pl. 12345678-12345678-12345678). */
export function formatHungarianBankAccount(raw: string): string {
  return groupDigits(raw, [8, 16], 24);
}

/** TAJ-szám maszk: 3-3-3 (9 számjegy, pl. 123-456-789). */
export function formatTajNumber(raw: string): string {
  return groupDigits(raw, [3, 6], 9);
}

/** Adóazonosító jel: 10 számjegy, kötőjel nélkül — csak számjegyre szűr + limit. */
export function formatTaxIdentifier(raw: string): string {
  return groupDigits(raw, [], 10);
}

/**
 * Egy form-objektumot validál szabály-mapja alapján.
 */
// A szabályok belső típusszűkítést végeznek (`typeof value !== 'string'` → no-op),
// így biztonságosan elfogadunk bármely V-jű ValidationRule<V>-t. A `ValidationRule<any>`
// használatát itt a variancia szándékosan engedi: a kontravariáns input-pozíció miatt
// ValidationRule<string|null|undefined> NEM hozzárendelhető ValidationRule<unknown>-hoz.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type AnyValidationRule = ValidationRule<any>;

export function validateForm<T extends Record<string, unknown>>(
  data: T,
  rules: { [K in keyof T]?: ReadonlyArray<AnyValidationRule> }
): FormErrors<T> {
  const errors: FormErrors<T> = {};
  for (const field in rules) {
    const fieldRules = rules[field];
    if (!fieldRules) continue;
    const value = data[field];
    for (const rule of fieldRules) {
      const error = rule(value);
      if (error) {
        errors[field] = error;
        break;  // első hibára abbahagyjuk a mezőt
      }
    }
  }
  return errors;
}
