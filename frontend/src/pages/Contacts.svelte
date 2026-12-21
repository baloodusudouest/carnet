<script>
  import { Button } from '$lib/components/ui/button/index.js'
  // Liste des contacts. iPhone : en-tête fixé en haut (recherche, tri, groupes) et index fin des
  // lettres sur le bord droit, qu'on peut parcourir du pouce. PC : liste à gauche, fiche à droite.
  import { onMount } from 'svelte'
  import { api } from '../lib/api.js'
  import { etat, erreur, rafraichirContacts, choisirTri } from '../lib/etat.svelte.js'
  import Avatar from '../components/Avatar.svelte'
  import Jauge from '../components/Jauge.svelte'
  import Plateformes from '../components/Plateformes.svelte'
  import Fiche from './Fiche.svelte'

  let { selection = null } = $props()
  let recherche = $state('')
  let groupe = $state(null)
  let manque = $state(etat.manque)   // filtre de manque (peut venir d'« À traiter »)
  etat.manque = null
  let groupes = $state([])
  let menuGroupes = $state(false)
  let hautEntete = $state(0)
  let liste = $state(null)
  // 3.3.2 : l'index des lettres commence sous l'en-tête ET sous le haut de la liste (titre, recherche, filtres
  // compris tant qu'on n'a pas défilé), et s'arrête au-dessus de la barre d'onglets du bas.
  let entete = $state(null)
  let hautIndex = $state(null)
  function placerIndex() {
    if (!liste) return
    const basEntete = entete?.getBoundingClientRect().bottom ?? 0
    hautIndex = Math.round(Math.max(basEntete, liste.getBoundingClientRect().top, 0) + 8)
  }
  $effect(() => {
    void liste; void hautEntete; void etat.contacts?.length
    placerIndex()
    window.addEventListener('scroll', placerIndex, { passive: true, capture: true })
    window.addEventListener('resize', placerIndex)
    return () => { window.removeEventListener('scroll', placerIndex, { capture: true }); window.removeEventListener('resize', placerIndex) }
  })

  const ALPHABET = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ', '#']
  const sansAccent = (t) => (t || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
  // Clé de tri : prénom puis nom, ou nom puis prénom ; une fiche d'entreprise se range à sa société
  const cle = (c) => sansAccent(etat.tri === 'nom'
    ? `${c.nom_famille || c.prenom || c.societe || c.nom} ${c.prenom}`
    : `${c.prenom || c.nom_famille || c.societe || c.nom} ${c.nom_famille}`).trim()
  const lettre = (c) => {
    const l = cle(c).charAt(0).toUpperCase()
    return /[A-Z]/.test(l) ? l : '#'
  }
  // Filtres : une information du tableau des attentes par manque, puis les cas à part
  const MANQUES = $derived([
    ...Object.entries(etat.criteres || {}).map(([cle, libelle]) => ({ cle, libelle })),
    { cle: 'sans_groupe', libelle: 'Sans groupe' }, { cle: 'sans_union', libelle: 'Sans union déclarée' },
    { cle: 'decedes', libelle: 'Décédés' }, { cle: 'a_revoir', libelle: 'À revoir' }, { cle: 'valide', libelle: 'Validées' },
  ])
  const correspond = (c, m) => m === 'a_revoir' ? c.statut === 'a_revoir' : m === 'valide' ? c.statut === 'valide'
    : m === 'sans_groupe' ? !c.groupes.length && !c.decede : m === 'sans_union' ? c.sans_union : m === 'decedes' ? c.decede
    : (c.manques || []).includes(m)
  const nombres = $derived(Object.fromEntries(MANQUES.map((m) => [m.cle, (etat.contacts || []).filter((c) => correspond(c, m.cle)).length])))
  const filtres = $derived.by(() => {
    const q = sansAccent(recherche.trim())
    const chiffres = recherche.replace(/\D/g, '')
    return (etat.contacts || []).filter((c) => (!groupe || c.groupes.includes(groupe)) && (!manque || correspond(c, manque)) && (!q ||
      sansAccent(`${c.nom} ${c.societe} ${c.fonction} ${c.courriel}`).includes(q) ||
      (chiffres.length >= 3 && c.valeur_tel.replace(/\D/g, '').includes(chiffres.replace(/^0/, '')))))
  })
  const sections = $derived.by(() => {
    const res = new Map()
    for (const c of [...filtres].sort((a, b) => cle(a).localeCompare(cle(b), 'fr'))) {
      const l = lettre(c)
      if (!res.has(l)) res.set(l, [])
      res.get(l).push(c)
    }
    return [...res.entries()].sort(([a], [b]) => (a === '#') - (b === '#') || a.localeCompare(b))
  })
  const presentes = $derived(new Set(sections.map(([l]) => l)))

  function sauter(l) {
    // Lettre absente : la suivante présente
    const cible = ALPHABET.slice(ALPHABET.indexOf(l)).find((x) => presentes.has(x))
    const el = cible && document.getElementById('lettre-' + cible)
    if (!el) return
    if (etat.large && liste) liste.scrollTo({ top: el.offsetTop - liste.offsetTop })
    else el.scrollIntoView({ block: 'start' })
  }
  // Index du pouce : glisser le long des lettres fait défiler la liste
  function parcourir(e) {
    const el = document.elementFromPoint(e.clientX, e.clientY)
    if (el?.dataset?.lettre) sauter(el.dataset.lettre)
  }

  onMount(async () => {
    try {
      if (!etat.contacts) await rafraichirContacts()
      groupes = (await api.get('/api/groupes')).filter((g) => g.nombre)
    } catch (e) { erreur(e) }
  })
</script>

<svelte:window onclick={(e) => { if (menuGroupes && !e.target.closest?.('.menu')) menuGroupes = false }} />

<div class="contacts" class:large={etat.large} style:--haut-entete="{hautEntete}px">
  <section class="volet-liste">
    <div class="entete" bind:this={entete} bind:clientHeight={hautEntete}>
      <div class="ligne-titre">
        <h1 class="titre">Contacts <span class="discret nombre">{filtres.length !== (etat.contacts?.length ?? 0) ? `${filtres.length} / ` : ''}{etat.contacts?.length ?? ''}</span></h1>
        <Button variant="outline" class="co-importer importer" href="#/completer">À compléter</Button>
      </div>
      <input class="recherche" type="search" placeholder="Nom, société, numéro…" bind:value={recherche} aria-label="Chercher un contact" />
      <div class="outils">
        <div class="tri" role="group" aria-label="Trier par">
          <Button variant="ghost" class="h-auto min-h-(--hauteur-bouton) whitespace-normal" aria-pressed={etat.tri === 'prenom'} onclick={() => choisirTri('prenom')}>Prénom</Button>
          <Button variant="ghost" class="h-auto min-h-(--hauteur-bouton) whitespace-normal" aria-pressed={etat.tri === 'nom'} onclick={() => choisirTri('nom')}>Nom</Button>
        </div>
        {#if groupes.length}
          <div class="menu">
            <Button variant="ghost" class="co-pastille pastille h-auto min-h-(--hauteur-bouton) whitespace-normal" aria-pressed={!!groupe} aria-expanded={menuGroupes} onclick={() => (menuGroupes = !menuGroupes)}>
              {groupe || 'Groupes'} <span aria-hidden="true">▾</span>
            </Button>
            {#if menuGroupes}
              <div class="panneau-groupes feuille" role="menu">
                <Button variant="ghost" class="h-auto min-h-(--hauteur-bouton) whitespace-normal" role="menuitemradio" aria-checked={!groupe} onclick={() => { groupe = null; menuGroupes = false }}>
                  Tous les contacts <span class="discret">{etat.contacts?.length}</span></Button>
                {#each groupes as g}
                  <Button variant="ghost" class="h-auto min-h-(--hauteur-bouton) whitespace-normal" role="menuitemradio" aria-checked={groupe === g.nom} onclick={() => { groupe = g.nom; menuGroupes = false }}>
                    {g.nom} <span class="discret">{g.nombre}</span></Button>
                {/each}
              </div>
            {/if}
          </div>
        {/if}
      </div>
      {#if etat.contacts?.length}
        <div class="manques" role="group" aria-label="Filtrer par complétude">
          {#each MANQUES.filter((m) => nombres[m.cle] || manque === m.cle) as m}
            <Button variant="ghost" class="co-pastille pastille h-auto min-h-(--hauteur-bouton) whitespace-normal" aria-pressed={manque === m.cle} onclick={() => (manque = manque === m.cle ? null : m.cle)}>
              {m.libelle} <span class="discret">{nombres[m.cle]}</span></Button>
          {/each}
        </div>
      {/if}
    </div>

    {#if !etat.contacts}
      <p class="discret">Chargement…</p>
    {:else if !filtres.length}
      <p class="discret vide">Aucun contact ne correspond{recherche ? ` à « ${recherche} »` : ''}.</p>
    {:else}
      <div class="carnet">
        <div class="liste" bind:this={liste}>
          {#each sections as [l, membres] (l)}
            <!-- Une section par lettre : son titre reste collé en haut jusqu'à la lettre suivante -->
            <section class="groupe-lettre">
            <h2 id={'lettre-' + l} class="lettre titre">{l}</h2>
            <ul>
              {#each membres as c (c.uid)}
                <li>
                  <a class="ligne" href={'#/contacts/' + encodeURIComponent(c.uid)} aria-current={selection === c.uid ? 'true' : undefined}>
                    <Jauge score={c.score} total={c.total} statut={c.statut}><Avatar uid={c.uid} nom={c.nom} photo={c.a_photo} /></Jauge>
                    <span class="texte">
                      <span class="nom">{#if c.decede}<span class="croix" title="Décédé(e)" aria-label="Décédé(e)">†</span>{' '}{/if}{c.nom}{#if c.a_traiter}<span class="marque" aria-label="À traiter"></span>{/if}</span>
                      <span class="discret detail">{[c.societe, c.telephone].filter(Boolean).join(', ')}</span>
                    </span>
                    <Plateformes liste={c.plateformes} />
                  </a>
                </li>
              {/each}
            </ul>
            </section>
          {/each}
        </div>
        {#if etat.large}
          <!-- PC : la tranche du carnet, une lettre par onglet -->
          <nav class="tranche" aria-label="Aller à la lettre">
            {#each sections as [l]}<Button variant="ghost" class="h-auto min-h-(--hauteur-bouton) whitespace-normal" onclick={() => sauter(l)}>{l}</Button>{/each}
          </nav>
        {:else}
          <!-- iPhone : index fin, à parcourir du pouce comme dans Contacts -->
          <nav class="index" aria-label="Aller à la lettre" style:top={hautIndex === null ? null : `${hautIndex}px`}
               onpointerdown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); parcourir(e) }}
               onpointermove={(e) => e.buttons && parcourir(e)}>
            {#each ALPHABET as l}
              <Button variant="ghost" class={['h-auto min-h-(--hauteur-bouton) whitespace-normal', !presentes.has(l) && 'absente']} data-lettre={l} onclick={() => sauter(l)} tabindex={presentes.has(l) ? 0 : -1}>{l}</Button>
            {/each}
          </nav>
        {/if}
      </div>
    {/if}
  </section>


  {#if etat.large}
    <section class="volet-fiche">
      {#if selection}
        {#key selection}<Fiche uid={selection} panneau />{/key}
      {:else}
        <p class="discret vide">Choisis un contact dans la liste.</p>
      {/if}
    </section>
  {/if}
</div>

<style>
  .croix { color: var(--color-mine); font-weight: 400; }
  :global(.co-importer) { min-height: 2.4rem; }
  .contacts { max-width: 46rem; }
  .entete {
    position: sticky; z-index: 6; top: env(safe-area-inset-top); background: var(--color-cuir);
    padding: 0.25rem 0 0.5rem; display: grid; gap: 0.5rem;
  }
  .ligne-titre { display: flex; align-items: baseline; justify-content: space-between; gap: 1rem; }
  h1 { font-size: var(--text-titre); }
  .nombre { font-family: var(--font-sans); font-size: var(--text-courant); font-weight: 400; }
  .outils { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
  .tri { display: inline-flex; border: 1px solid var(--color-couture); border-radius: 9999px; padding: 2px; }
  .tri :global(button) { min-height: 2.5rem; padding: 0 1rem; border-radius: 9999px; color: var(--color-mine); font-size: var(--text-secondaire); }
  .tri :global(button[aria-pressed='true']) { background: color-mix(in srgb, var(--color-onglet) 16%, transparent); color: var(--color-papier); }
  .menu { position: relative; }
  .panneau-groupes {
    position: absolute; right: 0; top: calc(100% + 0.35rem); z-index: 10; min-width: 15rem; max-height: 60dvh; overflow-y: auto;
    display: grid; padding: 0.25rem; box-shadow: 0 10px 28px rgb(0 0 0 / 0.5);
  }
  .panneau-groupes :global(button) {
    display: flex; justify-content: space-between; gap: 1rem; text-align: left; min-height: 2.75rem; padding: 0 0.75rem; border-radius: 6px;
  }
  .panneau-groupes :global(button[aria-checked='true']) { color: var(--color-onglet); }
  .panneau-groupes :global(button:hover) { background: var(--color-cuir); }
  .carnet { display: grid; grid-template-columns: 1fr auto; gap: 0.25rem; }
  .lettre {
    position: sticky; z-index: 1; top: calc(env(safe-area-inset-top) + var(--haut-entete)); background: var(--color-cuir);
    color: var(--color-onglet); font-size: var(--text-intertitre); padding: 0.5rem 0 0.25rem; border-bottom: 1px solid var(--color-couture);
    scroll-margin-top: calc(env(safe-area-inset-top) + var(--haut-entete));
  }
  .ligne { display: flex; align-items: center; gap: 0.5rem; min-height: 3.5rem; padding: 0.25rem 0.25rem; border-radius: 8px; }
  .ligne:hover, .ligne[aria-current] { background: var(--color-reliure); }
  .ligne[aria-current] { box-shadow: inset 3px 0 0 var(--color-onglet); }
  .texte { display: grid; min-width: 0; flex: 1; }
  .manques { display: flex; gap: 0.25rem; overflow-x: auto; scrollbar-width: none; margin-right: -0.25rem; }
  .manques :global(.co-pastille) { flex: none; min-height: 2.25rem; font-size: var(--text-secondaire); }
  .ligne :global(.plateformes) { flex: none; max-width: 5.5rem; justify-content: flex-end; }
  .nom { font-family: var(--font-livre); font-size: var(--text-intertitre); display: flex; align-items: center; gap: 0.5rem; }
  .detail { font-size: var(--text-secondaire); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .marque { width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--color-onglet); flex: none; }
  .vide { padding: 2rem 0; }

  /* iPhone : index fin, fixé sur le bord droit, sous l'en-tête */
  .index {
    position: fixed; z-index: 7; right: 2px; top: calc(env(safe-area-inset-top) + var(--haut-entete) + 0.5rem);
    bottom: calc(4.25rem + env(safe-area-inset-bottom)); display: flex; flex-direction: column; justify-content: center;
    touch-action: none; padding: 0 2px;
  }
  .index :global(button) {
    flex: 1 1 0; min-height: 0; max-height: 1.35rem; width: 1.4rem; font-size: var(--text-mini); font-weight: 600; color: var(--color-onglet);
    display: grid; place-items: center;
  }
  .index :global(button.absente) { color: var(--color-tranche); }
  .liste { padding-right: 1rem; }

  /* PC : deux volets, la liste défile seule */
  .contacts.large { max-width: none; display: grid; grid-template-columns: minmax(20rem, 26rem) minmax(0, 1fr); gap: 2rem; }
  .large .volet-liste { position: sticky; top: 1.75rem; height: calc(100dvh - 3.5rem); display: flex; flex-direction: column; min-height: 0; }
  .large .entete { position: static; }
  .large .carnet { flex: 1; min-height: 0; }
  .large .liste { overflow-y: auto; padding-right: 0.25rem; }
  .large .lettre { top: 0; scroll-margin-top: 0; }
  .large .volet-fiche { min-width: 0; }
  .tranche { display: flex; flex-direction: column; overflow-y: auto; scrollbar-width: none; }
  .tranche :global(button) {
    width: 2rem; min-height: 1.6rem; font-family: var(--font-livre); font-weight: 600; font-size: var(--text-secondaire);
    color: var(--color-sur-onglet); background: var(--color-onglet); border-radius: 0 6px 6px 0; margin-bottom: 2px;
    box-shadow: inset 3px 0 0 rgb(0 0 0 / 0.18);
  }
  .tranche :global(button:nth-child(even)) { background: color-mix(in srgb, var(--color-onglet) 86%, var(--color-cuir)); }
</style>
