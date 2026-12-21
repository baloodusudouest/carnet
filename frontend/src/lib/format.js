// Petites fonctions de texte communes aux écrans.
// Une aide de réglage : majuscule au début, point à la fin.
export function phrase(texte) {
  const t = String(texte || '').trim()
  if (!t) return ''
  const m = t[0].toLocaleUpperCase('fr') + t.slice(1)
  return /[.!?…»)]$/.test(m) ? m : m + '.'
}
