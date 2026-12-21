// Plateformes suivies par carnet : abréviation, nom et teinte (pas de logos de marque)
export const PLATEFORMES = {
  icloud: { court: 'iC', nom: 'iCloud', teinte: '#8fa9c7' },
  immich: { court: 'Im', nom: 'Immich', teinte: '#c79bd6' },
  arbre: { court: 'Ra', nom: 'Racines', teinte: '#8fbf8f' },
  linkedin: { court: 'Li', nom: 'LinkedIn', teinte: '#6fa3d8' },
  facebook: { court: 'Fb', nom: 'Facebook', teinte: '#7f95e0' },
  instagram: { court: 'Ig', nom: 'Instagram', teinte: '#e08fb3' },
  x: { court: 'X', nom: 'X (Twitter)', teinte: '#d6d0c8' },
  whatsapp: { court: 'Wa', nom: 'WhatsApp', teinte: '#7fcf98' },
  telegram: { court: 'Tg', nom: 'Telegram', teinte: '#76c0e6' },
  sillage: { court: 'Si', nom: 'Sillage', teinte: '#d9b98a' },     // 3.26.0 : n'est jamais « liée » : montrée sur la fiche seulement
}
export const ORDRE = Object.keys(PLATEFORMES).filter((p) => p !== 'sillage')
export const ORDRE_FICHE = Object.keys(PLATEFORMES)
// Réseaux qu'on rattache depuis la fiche
export const RESEAUX = ['facebook', 'instagram', 'x', 'telegram', 'whatsapp']
