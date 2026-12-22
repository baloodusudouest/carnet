<script>
  // 3.27 : le bloc « Foyer » d'une fiche qui représente plusieurs personnes : ses membres (ajouter une fiche, en créer une,
  // retirer) et le moyen de défaire le foyer. Tout ce qui est propre à une personne est lu sur la fiche du membre.
  import { Button } from '$lib/components/ui/button/index.js'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'
  import { dateCourte } from '$lib/dates.ts'
  import { api } from '../lib/api.js'
  import { dire, erreur, etat, rafraichirContacts } from '../lib/etat.svelte.js'
  import Avatar from './Avatar.svelte'

  let { uid, donnees, onchange = () => {} } = $props()

  const e = $derived(encodeURIComponent(uid))
  const membres = $derived(donnees.membres || [])
  const proposes = $derived(donnees.proposes || [])
  let recherche = $state('')
  let prenom = $state('')
  let nom = $state(donnees.fiche.nom && !/[&+/]/.test(donnees.fiche.nom) ? donnees.fiche.nom.replace(/^(m\.? et mme|mr ?& ?mrs)\s+/i, '') : '')
  let attente = $state(false)

  const candidats = $derived.by(() => {
    const q = recherche.trim().toLowerCase()
    if (q.length < 2) return []
    const deja = new Set(membres.map((m) => m.uid))
    return (etat.contacts || []).filter((c) => c.uid !== uid && !c.foyer && !deja.has(c.uid) && c.nom.toLowerCase().includes(q)).slice(0, 6)
  })

  const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']
  function date(v) {
    if (v.startsWith('--')) return `${Number(v.slice(5, 7))} ${MOIS[Number(v.slice(2, 4)) - 1]}`
    return v.length === 10 ? dateCourte(v) : v
  }

  async function faire(chemin, corps) {
    attente = true
    try {
      const res = await api.post(`/api/contacts/${e}/foyer${chemin}`, corps || {})
      dire(res.message)
      await rafraichirContacts()
      await onchange()
      return true
    } catch (err) { erreur(err); return false } finally { attente = false }
  }
  async function ajouter(membre) {
    if (await faire('/membres', { membre })) recherche = ''
  }
  async function creer(ev) {
    ev.preventDefault()
    if (await faire('/creer', { prenom, nom })) prenom = ''
  }
</script>

<div class="feuille bloc foyer">
  <h2 class="titre">Foyer</h2>
  <p class="discret petit">Cette fiche représente plusieurs personnes : elle garde ce qui est commun (téléphone, adresse, e-mail).
    Allergies, anniversaire et fête sont ceux de chaque membre, lus sur sa fiche.</p>

  {#if membres.length}
    <ul class="liste" aria-label="Membres du foyer">
      {#each membres as m (m.uid)}
        <li class="carte">
          <a class="membre" href={'#/contacts/' + encodeURIComponent(m.uid)}>
            <Avatar uid={m.uid} nom={m.nom} photo={m.a_photo} taille={36} /><span>{m.nom}</span></a>
          <p class="petit">
            {#if m.alimentation.allergies?.length}<span class="allergie">Allergie : {m.alimentation.allergies.join(', ')}</span>
            {:else}<span class="discret">{m.alimentation.aucune ? 'Aucune allergie connue' : 'Allergies : à demander'}</span>{/if}
            {#if m.alimentation.intolerances?.length}<span>Intolérance : {m.alimentation.intolerances.join(', ')}</span>{/if}
          </p>
          <p class="discret petit">
            <span>{m.anniversaire ? `Anniversaire : ${date(m.anniversaire)}` : 'Anniversaire inconnu'}</span>
            {#if m.fete && !m.decede}<span>Fête : {date(m.fete)}</span>{/if}
          </p>
          <div><BoutonMaintenu nom="Retirer du foyer" forme="bouton" disabled={attente} onconfirme={() => faire('/retirer', { membre: m.uid })} /></div>
        </li>
      {/each}
    </ul>
  {/if}
  {#if membres.length < 2}<p class="discret">Ajoute au moins deux personnes.</p>{/if}

  {#if proposes.length}
    <div class="proposes">
      <p class="discret petit">D'après le nom de la fiche :</p>
      {#each proposes as p (p.nom_fiche)}
        {#if p.uid}
          <Button variant="outline" class="fo-choix" disabled={attente} onclick={() => ajouter(p.uid)}>Ajouter {p.nom_fiche}</Button>
        {:else}
          <Button variant="outline" class="fo-choix" disabled={attente} onclick={() => { prenom = p.prenom; nom = p.nom }}>Préparer la fiche de {p.nom_fiche}</Button>
        {/if}
      {/each}
    </div>
  {/if}

  <label class="champ"><span class="discret petit">Ajouter une fiche existante</span>
    <input type="search" bind:value={recherche} placeholder="Nom de la personne" autocomplete="off" /></label>
  {#if candidats.length}
    <div class="proposes">
      {#each candidats as c (c.uid)}
        <Button variant="outline" class="fo-choix" disabled={attente} onclick={() => ajouter(c.uid)}>{c.nom}</Button>
      {/each}
    </div>
  {/if}

  <form class="creer" onsubmit={creer}>
    <p class="discret petit">Ou créer la fiche d'une personne (elle est écrite dans iCloud, sans téléphone ni adresse) :</p>
    <label class="champ"><span class="discret petit">Prénom</span><input bind:value={prenom} autocomplete="off" /></label>
    <label class="champ"><span class="discret petit">Nom</span><input bind:value={nom} autocomplete="off" /></label>
    <Button type="submit" disabled={attente || !prenom.trim()}>Créer et ajouter</Button>
  </form>

  <div><BoutonMaintenu nom="Défaire le foyer" forme="bouton" disabled={attente} onconfirme={() => faire('/defaire')} /></div>
</div>

<style>
  .bloc { padding: 1rem; display: grid; gap: 0.75rem; }
  .titre { font-size: var(--text-intertitre); margin: 0; }
  .liste { display: grid; gap: 0.5rem; padding: 0; margin: 0; list-style: none; }
  .carte { border-radius: 10px; background: var(--color-cuir); border: 1px solid var(--color-couture); padding: 0.75rem; display: grid; gap: 0.25rem; min-width: 0; }
  .carte p { margin: 0; display: flex; flex-wrap: wrap; gap: 0.25rem 0.75rem; overflow-wrap: anywhere; }
  .membre { display: flex; align-items: center; gap: 0.75rem; min-height: 2.75rem; color: var(--color-papier); overflow-wrap: anywhere; }
  .allergie { color: var(--color-alerte); font-weight: 600; }
  .proposes { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
  .proposes p { flex-basis: 100%; margin: 0; }
  :global(.fo-choix) { max-width: 100%; height: auto; min-height: var(--hauteur-bouton); white-space: normal; }
  .champ { display: grid; gap: 0.25rem; min-width: 0; }
  .creer { display: grid; gap: 0.5rem; justify-items: start; }
  .creer .champ { justify-self: stretch; }
  .creer p { margin: 0; }
  .petit { font-size: var(--text-secondaire); }
</style>
