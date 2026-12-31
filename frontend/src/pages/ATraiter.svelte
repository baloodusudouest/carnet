<script>
  import { dateCourte } from '$lib/dates.ts'
  import { Button } from '$lib/components/ui/button/index.js'
  import Repliable from '$lib/components/Repliable.svelte'
  import { onMount } from 'svelte'
  import { api } from '../lib/api.js'
  import { aller, etat, erreur, dire, rafraichirAccueil } from '../lib/etat.svelte.js'
  import Point from '../components/Point.svelte'
  import { ICONES_TUILES } from '../lib/icones.js'
  import Icone from '$lib/components/Icone.svelte'
  import AllerALaTuile from '../lib/services/AllerALaTuile.svelte'

  // `mode` : « decider » (À traiter : seulement ce qui attend une décision) ou « completer » (À compléter : les informations
  // qui manquent, à ton rythme, hors du compteur du rail)
  let { mode = 'decider' } = $props()
  const completer = $derived(mode === 'completer')
  const duMode = (t) => completer ? !t.compte : t.compte
  let points = $state(null)
  let choisi = $state(null)   // PC : point affiché à droite
  // Manques (2.8) : des informations attendues et absentes. Ce ne sont pas des décisions : ils ne
  // comptent pas dans le compteur de l'onglet, et chaque ligne mène à la liste des fiches.
  let manques = $state(null)
  // 2.21 : personnes des scans de Millésime sans date de naissance (hors compteur, comme « incomplet »)
  let sansAnniversaire = $state(null)
  // 3.1 : personnes envoyées par une appli (Gazette, Douze points…) que carnet n'a pas reconnues
  let aRattacher = $state(null)
  let choixFiche = $state({})      // ligne → texte cherché
  async function chargerARattacher() {
    try { aRattacher = (await api.get('/api/evenements/a-rattacher')).personnes } catch (e) { erreur(e) }
  }
  const proposees = (q) => {
    const t = (q || '').trim().toLowerCase()
    return t.length < 2 ? [] : (etat.contacts || []).filter((c) => c.nom.toLowerCase().includes(t)).slice(0, 5)
  }
  async function rattacherEvt(p, uid) {
    try { await api.put(`/api/evenements/personnes/${p.id}/rattacher`, { uid }); dire('Rattaché à la fiche.'); await chargerARattacher(); await charger(); rafraichirAccueil() }
    catch (e) { erreur(e) }
  }
  async function ecarterEvt(p) {
    try { await api.effacer(`/api/evenements/personnes/${p.id}`); dire('Écarté : pas quelqu\'un de carnet.'); await chargerARattacher(); await charger(); rafraichirAccueil() }
    catch (e) { erreur(e) }
  }
  // 3.24 : lieux placés au centre de leur commune ou introuvables : le propriétaire ouvre Google Maps et colle le point
  let aPreciser = $state(null)
  let colle = $state({})           // uid → texte collé
  let loin = $state({})            // uid → message « à N km de sa commune »
  let enCoursLieu = $state(null)
  async function chargerLieux() {
    try { aPreciser = await api.get('/api/lieux/a-preciser') } catch (e) { erreur(e) }
  }
  function lieuFait(l, n, quoi) {
    aPreciser = aPreciser.filter((x) => x.uid !== l.uid)
    if (n > 1) chargerLieux()
    tuiles = tuiles.map((t) => t.cle === 'lieux' ? { ...t, nombre: Math.max(0, t.nombre - n) } : t)
    dire(quoi + (n > 1 ? ` (${n} fiches à cette adresse).` : '.'))
    rafraichirAccueil()
  }
  async function poserPoint(l, forcer = false) {
    enCoursLieu = l.uid
    try {
      const r = await api.post(`/api/lieux/${encodeURIComponent(l.uid)}/point`, { texte: colle[l.uid] || '', forcer })
      if (!r.ok) { loin = { ...loin, [l.uid]: r.message }; return }
      loin = { ...loin, [l.uid]: '' }
      lieuFait(l, r.fiches, 'Point de la maison enregistré')
    } catch (e) { erreur(e) } finally { enCoursLieu = null }
  }
  async function communeSuffit(l) {
    enCoursLieu = l.uid
    try { const r = await api.post(`/api/lieux/${encodeURIComponent(l.uid)}/commune`, {}); lieuFait(l, r.fiches, 'Centre de la commune gardé') }
    catch (e) { erreur(e) } finally { enCoursLieu = null }
  }
  const NOMS_TYPES = { sejour: 'Séjour', douze_points: 'Douze points', gazette: 'La Gazette', recidive: 'La Récidive', livre_or: 'Livre d\'or', autre: 'Événement' }
  function ouvrirManque(cle) { etat.manque = cle; aller('contacts') }

  // 2.9 : une tuile par type de chose à traiter ; toucher une tuile ouvre sa liste
  let tuiles = $state([])
  let tuile = $state(null)    // clé de la tuile ouverte, ou null : la grille
  // Actions groupées : seulement dans une tuile, avec une seule réponse possible pour tous
  const LOTS = {
    reseaux: [{ action: 'lier', libelle: 'Tout lier' }, { action: 'ignorer', libelle: 'Tout ignorer' }],
    forme: [{ action: 'appliquer', libelle: 'Tout appliquer' }, { action: 'ignorer', libelle: 'Tout ignorer' }],
    immich: [{ action: 'ignorer', libelle: 'Tout ignorer' }],
    imports: [{ action: 'ignorer', libelle: 'Tout ignorer' }],
    liens: [{ action: 'appliquer', libelle: 'Corriger tous les liens' }],   // 2.22
  }
  const AIDES = {
    foyers: 'Fiches dont le nom désigne plusieurs personnes (« & », « et », « M. et Mme »). Rien n\'est fait sans toi : « Ce n\'est pas un foyer » est retenu.',
    icloud: 'Fiches modifiées, créées ou supprimées sur l\'iPhone, et conflits d\'écriture.',
    immich: 'Liaisons proposées, noms et dates de naissance qui diffèrent d\'Immich.',
    arbre: 'Mariages manquants, noms et liens familiaux qui diffèrent de l\'arbre (Racines). Un nom ou une date de mariage corrigés ici sont écrits dans l\'arbre par Racines.',
    liens: 'Liens à accorder au genre de la personne (frère, sœur, père, mère).',
    evenements: 'Personnes envoyées par Gazette, Douze points ou une autre appli que carnet n\'a pas reconnues sans doute possible. Rattache-les à leur fiche, ou écarte un invité de passage.',
    propositions: 'Corrections proposées par des invités depuis l\'arbre de Sillage. Elles se corrigent dans Racines ; « C\'est fait » les retire ensuite.',
    lieux: 'Fiches placées au centre de leur commune (Nominatim n\'a pas trouvé le numéro) ou à l\'adresse introuvable. Ouvre Google Maps, fais un clic droit sur la maison, copie les coordonnées (première ligne du menu) et colle-les ici ; un lien Google Maps de la maison marche aussi. Douze points zoomera alors sur la maison. Cette tuile ne compte pas dans le chiffre de l\'onglet.',
    genre: 'Personnes dont carnet ne connaît pas le genre. Il reste dans carnet (dans l\'arbre, il se corrige dans Racines). Cette tuile ne compte pas dans le chiffre de l\'onglet.',
  }
  function ouvrir(t) {
    if (t.cle === 'sans_groupe') { etat.manque = 'sans_groupe'; aller('contacts'); return }
    tuile = t.cle; aConfirmer = null; choisi = null; limite = TRANCHE
    if (t.cle === 'sans_anniversaire') chargerSansAnniversaire()
    if (t.cle === 'evenements') chargerARattacher()
    if (t.cle === 'lieux') chargerLieux()
  }
  const ouverte = $derived(tuiles.find((t) => t.cle === tuile))
  // 2.22 : une question « femme ou homme ? » demande une réponse, elle ne part jamais dans un lot « appliquer »
  const pourLot = (action) => visibles.filter((p) => !(action === 'appliquer' && p.motif === 'genre'))
  // 2.22.3 : une tuile peut porter des centaines de points : ils s'affichent par tranches
  const TRANCHE = 30
  let limite = $state(TRANCHE)
  const montres = $derived(visibles.slice(0, limite))
  let lotEnCours = $state(false)
  let aConfirmer = $state(null)   // action groupée en attente de confirmation, avec son aperçu
  // Avant « Confirmer » : carnet dit ce que le lot fera (écritures dans iCloud, plafond, lecture seule)
  async function annoncer(l) {
    try {
      const apercu = await api.post('/api/a-traiter-lot/apercu', { ids: pourLot(l.action).map((p) => p.id), action: l.action })
      aConfirmer = { ...l, apercu }
    } catch (e) { erreur(e) }
  }
  function annonce(a) {
    const n = a.points
    if (!a.ecrit) return `${n} point(s) seront écartés et ne seront plus proposés. Rien n'est écrit dans iCloud.`
    if (a.lecture_seule) return `Mode lecture seule : ces ${n} écriture(s) dans iCloud seront refusées.`
    return `${a.a_ecrire} fiche(s) seront modifiées dans iCloud`
      + (a.reportes ? `, les ${a.reportes} autres attendront le lot suivant (${a.plafond} écritures au plus par lot)` : '')
      + `. Une copie d'iCloud est faite avant la première écriture du jour.`
  }
  async function lot(action) {
    const ids = pourLot(action).map((p) => p.id)
    aConfirmer = null
    if (!ids.length) return
    lotEnCours = true
    try {
      const r = await api.post('/api/a-traiter-lot', { ids, action })
      dire(`${r.faits} point(s) traité(s)`
           + (r.reportes ? `, ${r.reportes} remis au prochain lot (plafond d'écritures)` : '')
           + (r.erreurs.length ? `, ${r.erreurs.length} erreur(s) : ${r.erreurs[0]}` : '') + '.')
      await charger(); rafraichirAccueil()
    } catch (e) { erreur(e) } finally { lotEnCours = false }
  }
  const visibles = $derived(points && tuile ? points.filter((p) => p.tuile === tuile) : [])

  async function charger() {
    try { points = await api.get('/api/a-traiter') } catch (e) { erreur(e) }
    try { manques = await api.get('/api/manques') } catch { manques = null }
    try { tuiles = await api.get('/api/a-traiter-tuiles') } catch { tuiles = [] }
    if (tuile === 'sans_anniversaire') chargerSansAnniversaire()
  }
  async function chargerSansAnniversaire(forcer = false) {
    try { sansAnniversaire = await api.get('/api/sans-anniversaire' + (forcer ? '?forcer=true' : '')) } catch (e) { erreur(e) }
  }
  const affiche = $derived(visibles.find((p) => p.id === choisi) || visibles[0])
  function traite(p) {
    const i = visibles.findIndex((x) => x.id === p.id)
    points = points.filter((x) => x.id !== p.id)
    choisi = visibles[Math.min(i, visibles.length - 1)]?.id ?? null   // PC : le suivant s'affiche
    tuiles = tuiles.map((t) => t.cle === p.tuile ? { ...t, nombre: Math.max(0, t.nombre - 1) } : t)
    rafraichirAccueil()
  }
  onMount(charger)
</script>

<section class="page">
  <h1 class="titre">{completer ? 'À compléter' : 'À traiter'}</h1>
  <AllerALaTuile pret={points !== null && !tuile} />
  {#if !etat.accueil?.reference && etat.accueil?.icloud}
    <p class="discret">Première lecture d'iCloud en cours : elle sert de point de départ, rien n'est signalé avant.</p>
  {/if}

  {#if points === null}
    <p class="discret">Chargement…</p>
  {:else if !tuile}
    {#if !tuiles.some((t) => t.nombre && duMode(t))}
      <div class="vide">
        <p class="titre">{completer ? 'Rien à compléter.' : 'Rien à traiter.'}</p>
        <p class="discret">{completer
          ? 'Les fiches incomplètes, les anniversaires et les lieux à préciser arriveront ici.'
          : 'Les changements faits sur l\'iPhone, les différences avec Immich et l\'arbre et les doublons arriveront ici.'}</p>
      </div>
    {:else}
      <nav class="tuiles" aria-label="Types de choses à traiter">
        {#each tuiles.filter((t) => t.nombre && duMode(t)) as t (t.cle)}
          <Button variant="ghost" class={['at-tuile tuile h-auto min-h-(--hauteur-bouton) whitespace-normal', !t.compte && 'secondaire']} id={t.cle.replace('_', '-')} onclick={() => ouvrir(t)}>
            <Icone d={ICONES_TUILES[t.cle] || ''} taille={24} />
            <span class="chiffre">{t.nombre}</span>
            <span class="nom-tuile">{t.nom}</span>
          </Button>
        {/each}
      </nav>
      {#if completer}
        <p class="discret">Des informations à compléter, à ton rythme : elles ne comptent pas dans le chiffre du rail.</p>
      {:else}
        <p class="discret">Seulement ce qui attend une décision. Les informations à compléter sont dans <a class="underline underline-offset-3" href="#/completer">À compléter</a>.</p>
      {/if}
    {/if}
  {:else}
    <div class="retour-tuiles">
      <Button variant="outline" onclick={() => { tuile = null; aConfirmer = null; charger() }}>‹ Toutes les tuiles</Button>
      <h2 class="titre">{ouverte?.nom} <span class="discret">{ouverte?.nombre ?? ''}</span></h2>
    </div>
    {#if AIDES[tuile]}<p class="discret">{AIDES[tuile]}</p>{/if}
    {#if tuile === 'incomplet'}
      <div class="manques feuille">
        <p class="discret">Ce que les groupes attendent et qui n'est pas sur la fiche. Rien à décider ici : chaque ligne ouvre la liste des fiches. Les attentes se règlent dans <a class="underline underline-offset-3" href="#/reglages">Réglages</a>, bloc Attentes.</p>
        <Repliable titre="Ce qui manque" nombre={manques.lignes.length}>
        <ul>
          {#each manques.lignes as l (l.cle)}
            <li>
              <Button variant="ghost" class="at-ligne-manque ligne-manque h-auto min-h-(--hauteur-bouton) whitespace-normal" onclick={() => ouvrirManque(l.cle)}><span>{l.libelle}</span><span class="nombre">{l.nombre}</span></Button>
              {#if l.cle === 'photo'}<Button variant="outline" href="#/photos">Traiter dans Photos</Button>{/if}
            </li>
          {/each}
        </ul>
        </Repliable>
      </div>
    {:else if tuile === 'evenements'}
      <div class="manques feuille">
        {#if aRattacher === null}
          <p class="discret">Chargement…</p>
        {:else if !aRattacher.length}
          <p class="discret">Plus personne à rattacher.</p>
        {:else}
          <Repliable titre="Personnes à rattacher" nombre={aRattacher.length}>
          <ul aria-label="Personnes à rattacher">
            {#each aRattacher as p (p.id)}
              <li class="rattacher">
                <p><strong>{p.nom || p.immich}</strong> <span class="discret">— {NOMS_TYPES[p.type] ?? p.type}{p.titre ? ` « ${p.titre} »` : ''}, {dateCourte(p.date)} ({p.appli})</span></p>
                <input type="search" placeholder="Nom de sa fiche dans carnet" aria-label={'Fiche de ' + (p.nom || p.immich)}
                       bind:value={choixFiche[p.id]} />
                <span class="boutons-rattacher">
                  {#each proposees(choixFiche[p.id]) as c (c.uid)}
                    <Button variant="outline" onclick={() => rattacherEvt(p, c.uid)}>{c.nom}</Button>
                  {/each}
                  <Button variant="outline" onclick={() => ecarterEvt(p)}>Pas dans carnet</Button>
                </span>
              </li>
            {/each}
          </ul>
          </Repliable>
        {/if}
      </div>
    {:else if tuile === 'lieux'}
      <div class="manques feuille">
        {#if aPreciser === null}
          <p class="discret">Chargement…</p>
        {:else if !aPreciser.length}
          <p class="discret">Plus aucun lieu à préciser.</p>
        {:else}
          <Repliable titre="Lieux à préciser" nombre={aPreciser.length}>
          <ul aria-label="Lieux à préciser">
            {#each aPreciser as l (l.uid)}
              <li class="rattacher lieu" data-lieu={l.uid}>
                <p><a href={'#/contacts/' + encodeURIComponent(l.uid)}><strong>{l.nom}</strong></a>
                  <span class="discret">— {l.statut === 'ville' ? 'centre de la commune' : 'adresse introuvable'}</span></p>
                <p class="discret adresse"><a href={l.maps} target="_blank" rel="noopener noreferrer" title="Ouvrir dans Google Maps">{l.adresse}</a></p>
                <span class="boutons-rattacher">
                  <Button variant="outline" href={l.maps} target="_blank" rel="noopener noreferrer">Ouvrir dans Google Maps</Button>
                  {#if l.statut === 'ville'}
                    <Button variant="outline" disabled={enCoursLieu === l.uid} onclick={() => communeSuffit(l)}>La commune suffit</Button>
                  {/if}
                </span>
                <span class="saisie-lieu">
                  <input type="text" inputmode="text" autocomplete="off" placeholder="44.15, 0.61 ou lien Google Maps"
                         aria-label={'Point de la maison de ' + l.nom} bind:value={colle[l.uid]}
                         onkeydown={(e) => { if (e.key === 'Enter' && (colle[l.uid] || '').trim()) poserPoint(l) }} />
                  <Button disabled={enCoursLieu === l.uid || !(colle[l.uid] || '').trim()} onclick={() => poserPoint(l)}>Enregistrer le point</Button>
                </span>
                {#if loin[l.uid]}
                  <p class="avertissement" role="status">{loin[l.uid]}
                    <Button variant="outline" onclick={() => poserPoint(l, true)}>Oui, l'enregistrer</Button></p>
                {/if}
              </li>
            {/each}
          </ul>
          </Repliable>
          <p class="discret">Le point vaut pour toutes les fiches à la même adresse, et reste tant que l'adresse ne change pas. Douze points le voit dans les dix minutes (ou tout de suite par Connexion › carnet › Essayer).</p>
        {/if}
      </div>
    {:else if tuile === 'sans_anniversaire'}
      <div class="manques feuille">
        <p class="discret">Personnes nommées sur les scans que Millésime doit dater, sans date de naissance dans Immich : sans elle,
          Millésime ne peut pas estimer l'âge de leur visage. Saisis la date sur la fiche ; carnet la reporte dans Immich
          (Connexion › Immich › Synchroniser, ou la nuit).</p>
        {#if sansAnniversaire === null}
          <p class="discret">Lecture de Millésime…</p>
        {:else if !sansAnniversaire.length}
          <p class="discret">Plus personne : toutes les personnes des scans ont une date de naissance.</p>
        {:else}
          <Repliable titre="Personnes sans anniversaire" nombre={sansAnniversaire.length}>
          <ul aria-label="Personnes sans anniversaire">
            {#each sansAnniversaire as p (p.person_id)}
              <li>
                {#if p.uid}
                  <a class="ligne-manque" href={'#/contacts/' + encodeURIComponent(p.uid)}>
                    <span>{p.fiche}{#if p.fiche !== p.nom} <span class="discret">({p.nom} dans Immich)</span>{/if}</span>
                    <span class="nombre" title="scans où la personne apparaît">{p.scans}</span></a>
                {:else}
                  <span class="ligne-manque"><span>{p.nom} <span class="discret">— aucune fiche reliée dans carnet</span></span>
                    <span class="nombre">{p.scans}</span></span>
                {/if}
              </li>
            {/each}
          </ul>
          </Repliable>
          <p class="discret">Le nombre est celui des scans où la personne apparaît. Une personne sans fiche reliée se relie dans Connexion › Immich.</p>
        {/if}
        <p><Button variant="outline" onclick={() => chargerSansAnniversaire(true)}>Relire Millésime</Button></p>
      </div>
    {:else if !visibles.length}
      <p class="discret">Plus rien dans cette tuile.</p>
    {:else}
    {#if LOTS[tuile] && pourLot(LOTS[tuile][0].action).length > (LOTS[tuile][0].action === 'proposer' ? 0 : 1)}
      <div class="lot">
        {#if aConfirmer}
          <span class="discret annonce" role="status">{aConfirmer.libelle} : {annonce(aConfirmer.apercu)}</span>
          <Button disabled={lotEnCours || (aConfirmer.apercu.ecrit && aConfirmer.apercu.lecture_seule)} onclick={() => lot(aConfirmer.action)}>Confirmer</Button>
          <Button variant="outline" onclick={() => (aConfirmer = null)}>Annuler</Button>
        {:else}
          {#each LOTS[tuile] as l}
            <Button variant="outline" disabled={lotEnCours} onclick={() => annoncer(l)}>{l.libelle} ({pourLot(l.action).length})</Button>
          {/each}
        {/if}
      </div>
    {/if}
    {#if etat.large}
      <div class="deux-volets">
        <ul class="sommaire" aria-label="Points à traiter">
          {#each montres as p (p.id)}
            <li><Button variant="ghost" class="h-auto min-h-(--hauteur-bouton) whitespace-normal" aria-current={affiche?.id === p.id ? 'true' : undefined} onclick={() => (choisi = p.id)}>
              <span class="titre">{p.nom}</span><span class="motif">{p.titre}</span></Button></li>
          {/each}
        </ul>
        <div class="detail">
          {#if affiche}{#key affiche.id}<Point point={affiche} ontraite={traite} />{/key}{/if}
        </div>
      </div>
    {:else}
      <div class="liste">
        {#each montres as p (p.id)}
          <Point point={p} ontraite={traite} />
        {/each}
      </div>
    {/if}
    {#if visibles.length > limite}
      <p><Button variant="outline" onclick={() => (limite += TRANCHE)}>Afficher la suite ({visibles.length - limite} de plus)</Button></p>
    {/if}
    {/if}
  {/if}
</section>

<style>
  .tuiles { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.5rem; margin-bottom: 1rem; }
  :global(.at-tuile) { display: grid; gap: 0.25rem; justify-items: start; text-align: left; padding: 1rem 1rem; border-radius: 12px;
    border: 1px solid var(--color-couture); background: var(--color-reliure); color: var(--color-papier); }
  :global(.at-tuile:hover) { border-color: var(--color-onglet); }
  :global(.at-tuile) :global(svg) { color: var(--color-onglet); }
  :global(.at-tuile.secondaire) :global(svg) { color: var(--color-mine); }
  :global(.at-tuile.secondaire) { background: transparent; }
  .chiffre { font-size: var(--text-titre); font-weight: 300; letter-spacing: -0.03em; font-variant-numeric: tabular-nums; line-height: 1.15; }
  .nom-tuile { color: var(--color-mine); font-size: var(--text-secondaire); }
  .retour-tuiles { display: flex; align-items: center; gap: 1rem; flex-wrap: wrap; }
  .retour-tuiles h2 { font-size: var(--text-intertitre); }
  @media (min-width: 900px) { .tuiles { grid-template-columns: repeat(4, minmax(0, 1fr)); max-width: 60rem; } }
  .manques { padding: 1rem; display: grid; gap: 0.75rem; max-width: 40rem; }
  .manques ul { display: grid; }
  .manques li { display: flex; align-items: center; gap: 0.5rem; border-top: 1px solid var(--color-couture); }
  .ligne-manque { flex: 1; display: flex; justify-content: space-between; align-items: center; gap: 1rem; min-height: 3rem; text-align: left; }
  .ligne-manque:hover span:first-child { text-decoration: underline; text-underline-offset: 3px; }
  .ligne-manque .nombre { font-variant-numeric: tabular-nums; font-weight: 600; }
  .manques a:not(.bouton) { text-decoration: underline; text-underline-offset: 3px; }
  .page { max-width: 46rem; }
  .page:has(.deux-volets) { max-width: none; }
  .deux-volets { display: grid; grid-template-columns: minmax(18rem, 24rem) minmax(0, 46rem); gap: 1.5rem; align-items: start; }
  .sommaire { position: sticky; top: 1rem; max-height: calc(100dvh - 9rem); overflow-y: auto; display: grid; gap: 2px; }
  .sommaire :global(button) { width: 100%; display: grid; text-align: left; padding: 0.5rem 0.75rem; border-radius: 8px; }
  .sommaire :global(button:hover) { background: var(--color-reliure); }
  .sommaire :global(button[aria-current]) { background: var(--color-reliure); box-shadow: inset 3px 0 0 var(--color-onglet); }
  .sommaire .titre { font-size: var(--text-courant); }
  .sommaire .motif { color: var(--color-mine); font-size: var(--text-secondaire); }
  .detail { position: sticky; top: 1rem; }
  h1 { font-size: var(--text-titre); line-height: 1.1; margin-bottom: 1rem; }
  .liste { display: grid; gap: 0.75rem; }
  .annonce { flex-basis: 100%; }
  .lot { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin-bottom: 0.75rem; }
  .vide { padding: 3rem 0; }
  .lieu { display: grid !important; gap: 0.4rem; padding: 0.75rem 0; align-items: stretch !important; }
  .lieu .adresse { overflow-wrap: anywhere; }
  .saisie-lieu { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .saisie-lieu input { flex: 1 1 14rem; min-width: 0; }
  .avertissement { color: var(--color-papier); display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
  .vide .titre { font-size: var(--text-intertitre); font-weight: 500; margin-bottom: 0.25rem; }
  .rattacher { display: grid; gap: 0.5rem; padding: 0.5rem 0; border-bottom: 1px solid var(--color-couture); }
  .boutons-rattacher { display: flex; flex-wrap: wrap; gap: 0.5rem; }
</style>
