// 3.24.2 : une adresse cliquable ouvre Google Maps sur cette adresse (nouvel onglet ; sur iPhone, l'appli Google Maps
// si elle est installée). Rien n'est envoyé à Google tant que le propriétaire ne clique pas.

/** L'adresse sur une ligne : « rue, cp ville, pays » (retours à la ligne de la rue remplacés par des espaces). */
export function adresseSurUneLigne(a) {
  const rue = (a?.rue || '').split(/\s+/).filter(Boolean).join(' ')
  const ville = [a?.cp, a?.ville].map((x) => (x || '').trim()).filter(Boolean).join(' ')
  return [rue, ville, (a?.pays || '').trim()].filter(Boolean).join(', ')
}

/** Le lien de recherche Google Maps d'une adresse (objet {rue, cp, ville, pays} ou texte). */
export function lienMaps(a) {
  const texte = typeof a === 'string' ? a : adresseSurUneLigne(a)
  return 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(texte)
}
