// Appels à l'API de carnet. Une erreur renvoie le message lisible donné par le serveur.
// 3.12.0 (socle 0.13.0) : `champ` = champ de la fiche en cause quand le serveur le nomme (« anniversaire »,
// « dates_autres.2 »…) ; l'éditeur écrit alors le message sous ce champ.
export class ErreurApi extends Error {
  constructor(message, statut, champ = null) { super(message); this.statut = statut; this.champ = champ }
}

async function appel(methode, chemin, corps) {
  const options = { method: methode, headers: {}, credentials: 'same-origin' }
  if (corps instanceof Blob) {   // fichier envoyé tel quel (le serveur le lit en mémoire)
    options.headers['Content-Type'] = 'application/octet-stream'
    options.body = corps
  } else if (corps instanceof FormData) options.body = corps
  else if (corps !== undefined) {
    options.headers['Content-Type'] = 'application/json'
    options.body = JSON.stringify(corps)
  }
  const r = await fetch(chemin, options)
  if (r.status === 401 && !chemin.endsWith('/connexion')) {
    window.dispatchEvent(new CustomEvent('carnet:deconnecte'))
  }
  const texte = await r.text()
  let donnees = null
  try { donnees = texte ? JSON.parse(texte) : null } catch { donnees = texte }
  if (!r.ok) {
    const detail = donnees && typeof donnees === 'object' ? donnees.detail : donnees
    throw new ErreurApi(typeof detail === 'string' ? detail : `Erreur ${r.status}`, r.status,
                        donnees && typeof donnees === 'object' ? donnees.champ ?? null : null)
  }
  return donnees
}

export const api = {
  get: (c) => appel('GET', c),
  post: (c, corps = {}) => appel('POST', c, corps),
  put: (c, corps) => appel('PUT', c, corps),
  effacer: (c, corps) => appel('DELETE', c, corps),   // 2.33 : pépite de la fiche complète (corps : {le})
  envoyer: (fichier) => appel('POST', `/api/import?nom=${encodeURIComponent(fichier.name)}`, fichier),
}
