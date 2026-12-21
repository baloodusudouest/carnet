<script>
  // Réglages (3.26.0, charte commune 0.17.0) : par blocs, un « Enregistrer » par bloc ; puis le commun, toujours dans cet
  // ordre : Restaurer les réglages, Journal, lignes d'état, version et déconnexion.
  //  - « La nuit » : un seul bloc (le jour : interrupteur et heure) ; la nuit de chaque service est sur sa fiche, dans Connexion.
  //  - Ce qui n'est pas un service est ici : Sauvegardes d'iCloud (copies, export), Importer un fichier, Attentes, Exceptions.
  //  - Le Journal commun remplace « Écrit par carnet tout seul » et « Entrées du journal » : « Annuler » y reprend « Défaire ».
  //  - Aucun nom de variable, d'identifiant ni de date au format machine à l'écran.
  import { onMount } from 'svelte'
  import Moon from '@lucide/svelte/icons/moon'
  import ScanSearch from '@lucide/svelte/icons/scan-search'
  import Download from '@lucide/svelte/icons/download'
  import { api } from '$lib/api.js'
  import { NOM_APPLI } from '$lib/config.js'
  import { dateCourte, dateHeure } from '$lib/dates.ts'
  import { Button } from '$lib/components/ui/button/index.js'
  import Champ from '$lib/components/Champ.svelte'
  import Interrupteur from '$lib/components/Interrupteur.svelte'
  import Journal from '$lib/components/Journal.svelte'
  import Repliable from '$lib/components/Repliable.svelte'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'
  import BoutonSuivi from '$lib/components/BoutonSuivi.svelte'
  import Attentes from '../components/Attentes.svelte'
  import Import from '../components/Import.svelte'
  import { dire, erreur, etat, rafraichirAccueil, rafraichirContacts } from '$lib/etat.svelte.js'
  import { occupe, tache, telecharger } from '$lib/suivi.svelte.js'

  let { version = '', deconnecter, onversion = () => {} } = $props()

  const CHAMP = 'h-(--hauteur-bouton) min-w-0 rounded-lg border border-input bg-card px-3 text-courant outline-none focus:border-ring'
  let e = $state(null)                // GET /api/etat
  let exceptions = $state(null)
  let journal = $state(null)          // le Journal est rechargé par journal.lire(), jamais recréé
  let importOuvert = $state(false)
  const bloque = $derived(occupe() || etat.accueil?.tache?.etat === 'en_cours')

  async function charger() {
    try { [e, exceptions] = await Promise.all([api.get('/api/etat'), api.get('/api/exceptions')]) } catch (err) { erreur(err) }
  }
  async function fond(cle, chemin, corps, nom) {
    try { await tache(cle, chemin, corps, nom); await rafraichirContacts() } catch (err) { erreur(err) }
    charger(); journal?.lire()
  }

  // ------------------------------------------------------------ réglages d'usage : la nuit, ma fiche
  let noms = $state({})
  const nom = (cle) => noms[cle] ?? 'Un autre réglage'
  let r = $state(null)                // réglages enregistrés
  let nuit = $state({ actif: false, heure: '03:00' })
  let maFiche = $state('')
  let message = $state({ nuit: '', fiche: '' })
  let envoi = $state('')
  function remplir(x) {
    r = x
    const active = x.veille_heure && x.veille_heure !== 'off'
    nuit = { actif: !!active, heure: active ? x.veille_heure : (nuit.heure || '03:00') }
    maFiche = x.ma_fiche ?? ''
  }
  const modifieNuit = $derived(!!r && (nuit.actif ? nuit.heure : 'off') !== r.veille_heure)
  const modifieFiche = $derived(!!r && maFiche !== (r.ma_fiche ?? ''))
  const personnes = $derived((etat.contacts || []).filter((x) => x.prenom || x.nom_famille)
    .slice().sort((a, b) => a.nom.localeCompare(b.nom, 'fr')))
  async function lireReglages() {
    try { const rep = await api.get('/api/reglages'); noms = rep.noms ?? {}; remplir(rep.reglages) } catch (err) { erreur(err) }
  }
  async function enregistrer(bloc, corps) {
    envoi = bloc; message = { ...message, [bloc]: '' }
    try {
      remplir((await api.put('/api/reglages', corps)).reglages)
      message = { ...message, [bloc]: 'Réglage enregistré.' }
      journal?.lire(); charger()
    } catch (err) { message = { ...message, [bloc]: err.message } }
    envoi = ''
  }

  // ------------------------------------------------------------ analyse globale
  async function analyser(remettre) {
    await fond('analyse', '/api/analyse', remettre ? { remettre_a_zero: true, confirmation: 'REMETTRE' } : {}, 'analyse')
  }

  // ------------------------------------------------------------ sauvegardes d'iCloud
  let sauvegarde = $state(null)       // { nom, cartes }
  let choisies = $state([])
  let filtre = $state('')
  let restauration = $state(false)
  async function ouvrirSauvegarde(nomFichier) {
    if (!nomFichier) { sauvegarde = null; return }
    try { sauvegarde = { nom: nomFichier, cartes: await api.get(`/api/sauvegardes/${encodeURIComponent(nomFichier)}`) }; choisies = [] }
    catch (err) { erreur(err) }
  }
  async function remettreFiches() {
    restauration = true
    try {
      const res = await api.post(`/api/sauvegardes/${encodeURIComponent(sauvegarde.nom)}/restaurer`, { uids: choisies })
      dire(`${res.restaurees} fiche(s) remise(s), ${res.recreees} recréée(s)${res.erreurs.length ? `, ${res.erreurs.length} erreur(s)` : ''}.`)
      await rafraichirContacts(); journal?.lire(); ouvrirSauvegarde(sauvegarde.nom)
    } catch (err) { erreur(err) } finally { restauration = false }
  }
  const cartesVisibles = $derived((sauvegarde?.cartes || []).filter((c) =>
    c.etat !== 'identique' && (!filtre || c.nom.toLowerCase().includes(filtre.toLowerCase()))))
  const chargerFichier = (cle, url, nomFichier) => telecharger(cle, url, nomFichier).catch(erreur)

  // ------------------------------------------------------------ exceptions
  async function retirerException(x) {
    try {
      await api.post(`/api/contacts/${encodeURIComponent(x.uid)}/exception`, { info: x.info, oui: false })
      exceptions = await api.get('/api/exceptions'); rafraichirContacts(); rafraichirAccueil(); journal?.lire()
    } catch (err) { erreur(err) }
  }

  // ------------------------------------------------------------ restaurer depuis une sauvegarde de l'Anneau
  let rest = $state({ dates: null, le: '', diff: null, message: '', attente: false })
  const valeur = (v) => v === true ? 'oui' : v === false ? 'non' : (v === '' || v == null) ? '(vide)' : String(v)
  async function voirSauvegardes() {
    rest = { dates: null, le: '', diff: null, message: '', attente: true }
    try { rest.dates = (await api.get('/api/restaurer')).dates; if (!rest.dates.length) rest.message = 'L\'Anneau n\'a encore aucune sauvegarde de carnet.' }
    catch (err) { rest.message = err.message }
    finally { rest.attente = false }
  }
  async function choisirDate(le) {
    rest.le = le; rest.diff = null; rest.message = ''
    if (!le) return
    rest.attente = true
    try { rest.diff = await api.get('/api/restaurer?le=' + encodeURIComponent(le)) }
    catch (err) { rest.message = err.message }
    finally { rest.attente = false }
  }
  async function restaurer() {
    rest.attente = true
    try {
      const res = await api.post('/api/restaurer', { le: rest.le })
      remplir(res.reglages)
      dire(`Réglages restaurés (${res.changes.length} changement(s)).`)
      rest = { dates: null, le: '', diff: null, message: '', attente: false }
      charger(); journal?.lire()
    } catch (err) { rest.message = err.message; rest.attente = false }
  }

  onMount(() => { charger(); lireReglages(); if (!etat.contacts) rafraichirContacts().catch(() => {}) })
</script>

<header class="mb-5"><h1 class="titre">Réglages</h1></header>

{#if !e || !exceptions}
  <p class="text-secondaire text-muted-foreground" role="status">Chargement…</p>
{:else}
<div class="grid gap-3 md:grid-cols-2 md:gap-4">
  <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5 md:col-span-2" aria-label="La nuit">
    <div>
      <h2 class="text-intertitre font-semibold">La nuit</h2>
      <p class="mt-1 text-secondaire text-muted-foreground">
        Chaque nuit : sauvegarde d'iCloud, relecture, puis la synchronisation des services dont l'interrupteur « la nuit » est allumé sur leur fiche,
        dans <a class="underline underline-offset-3" href="#/connexion">Connexion</a>.
      </p>
    </div>
    {#if r}
      <form class="flex flex-col gap-3" onsubmit={(ev) => { ev.preventDefault(); enregistrer('nuit', { veille_heure: nuit.actif ? nuit.heure : 'off' }) }}>
        <div class="flex items-center justify-between gap-3 text-secondaire">
          <span id="libelle-nuit" class="min-w-0 font-medium">La nuit chaque jour</span>
          <Interrupteur bind:coche={nuit.actif} libelleId="libelle-nuit" />
        </div>
        {#if nuit.actif}
          <Champ label="Heure de la nuit"><input class={CHAMP + ' w-40'} type="time" bind:value={nuit.heure} required /></Champ>
        {/if}
        <div class="flex flex-wrap items-center gap-3">
          <Button type="submit" attente={!modifieNuit} disabled={envoi === 'nuit'}>{envoi === 'nuit' ? 'Enregistrement…' : 'Enregistrer'}</Button>
          {#if message.nuit}<p class="text-secondaire" role="status">{message.nuit}</p>{/if}
        </div>
      </form>
    {/if}
    <div class="flex flex-col items-start gap-2 border-t pt-4">
      <p class="text-secondaire text-muted-foreground">
        Dernière nuit : {e.nuit?.le ? dateHeure(e.nuit.le) : 'jamais'}{e.nuit ? `, ${e.nuit.ecrites} écriture(s), ${e.nuit.liaisons} liaison(s)` : ''}{#if e.nuit?.reportees}, {e.nuit.reportees} reportée(s) à la nuit suivante{/if}.
      </p>
      {#if e.nuit?.erreur}<p class="text-secondaire" role="alert">{e.nuit.erreur}</p>{/if}
      {#each e.nuit?.details || [] as d}<p class="text-secondaire text-muted-foreground">{d}</p>{/each}
      <BoutonSuivi cle="nuit" libelle="Lancer la nuit maintenant" icone={Moon} disabled={bloque} onclick={() => fond('nuit', '/api/nuit', {}, 'nuit')} />
    </div>
  </section>

  <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5" aria-label="Ma fiche">
    <div>
      <h2 class="text-intertitre font-semibold">Ma fiche</h2>
      <p class="mt-1 text-secondaire text-muted-foreground">Ta propre fiche : Douze points y fait converger les photos des invités. Son point est calculé depuis ton adresse, jamais envoyée en clair.</p>
    </div>
    {#if r}
      <form class="flex flex-col gap-3" onsubmit={(ev) => { ev.preventDefault(); enregistrer('fiche', { ma_fiche: maFiche }) }}>
        <Champ label="Ma fiche">
          <select class={CHAMP} bind:value={maFiche} data-ma-fiche>
            <option value="">(aucune)</option>
            {#each personnes as x (x.uid)}<option value={x.uid}>{x.nom}</option>{/each}
          </select>
        </Champ>
        <div class="flex flex-wrap items-center gap-3">
          <Button type="submit" attente={!modifieFiche} disabled={envoi === 'fiche'}>{envoi === 'fiche' ? 'Enregistrement…' : 'Enregistrer'}</Button>
          {#if message.fiche}<p class="text-secondaire" role="status">{message.fiche}</p>{/if}
        </div>
      </form>
    {/if}
  </section>

  <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5" aria-label="Analyse globale">
    <div>
      <h2 class="text-intertitre font-semibold">Analyse globale</h2>
      <p class="mt-1 text-secondaire text-muted-foreground">
        Relit Immich et l'arbre, recalcule doublons, manques et rapprochements des réseaux. Elle n'écrit rien dans iCloud.
        {e.statut.completude.validees} fiche(s) validée(s), {e.statut.completude.a_revoir} à revoir.
      </p>
    </div>
    <div><BoutonSuivi cle="analyse" libelle="Relancer l'analyse globale" icone={ScanSearch} disabled={bloque} onclick={() => analyser(false)} /></div>
    <div class="flex flex-col items-start gap-2 border-t pt-4">
      <p class="text-secondaire text-muted-foreground">
        À part, parce que cela efface : les {e.statut.completude.validees + e.statut.completude.a_revoir} validation(s) sont remises à zéro,
        chaque fiche devra être validée de nouveau, puis l'analyse repart. Maintiens le bouton pour confirmer.
      </p>
      <BoutonMaintenu nom="Remettre les validations à zéro…" forme="bouton" disabled={bloque} onconfirme={() => analyser(true)} />
    </div>
  </section>

  <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5 md:col-span-2" aria-label="Sauvegardes d'iCloud">
    <div>
      <h2 class="text-intertitre font-semibold">Sauvegardes d'iCloud</h2>
      <p class="mt-1 text-secondaire text-muted-foreground">Une copie complète avant la première écriture de chaque jour et chaque nuit. Gardées 30 jours, puis une par mois pendant un an.</p>
    </div>
    {#if !e.sauvegardes.length}
      <p class="text-secondaire text-muted-foreground">Aucune sauvegarde pour l'instant.</p>
    {:else}
      <Champ label="Sauvegarde à comparer">
        <select class={CHAMP} onchange={(ev) => ouvrirSauvegarde(ev.currentTarget.value)}>
          <option value="">Choisir une sauvegarde</option>
          {#each e.sauvegardes as s}<option value={s.nom}>{s.nom.replace(/^icloud-|\.vcf$/g, '')} ({Math.round(s.taille / 1024)} Ko)</option>{/each}
        </select>
      </Champ>
    {/if}
    <div class="flex flex-wrap items-start gap-3">
      {#if sauvegarde}
        <BoutonSuivi cle="sauvegarde" libelle="Télécharger cette sauvegarde" icone={Download} disabled={bloque}
                     onclick={() => chargerFichier('sauvegarde', `/api/sauvegardes/${encodeURIComponent(sauvegarde.nom)}/fichier`, sauvegarde.nom)} />
      {/if}
      <BoutonSuivi cle="export" libelle="Exporter tout le carnet (.vcf)" icone={Download} disabled={bloque}
                   onclick={() => chargerFichier('export', '/api/export.vcf', 'carnet.vcf')} />
    </div>
    <p class="text-secondaire text-muted-foreground">L'export reprend les cartes d'iCloud telles qu'à la dernière lecture, photos comprises : un seul fichier à ouvrir dans Contacts ou à garder ailleurs.</p>
    {#if sauvegarde}
      {#if !sauvegarde.cartes.some((c) => c.etat !== 'identique')}
        <p class="text-secondaire text-muted-foreground">Toutes les fiches de cette sauvegarde sont identiques à iCloud.</p>
      {:else}
        <Champ label="Filtrer par nom"><input class={CHAMP} type="search" bind:value={filtre} autocomplete="off" /></Champ>
        <Repliable titre="Fiches différentes" nombre={cartesVisibles.length}>
          <ul class="flex flex-col gap-1">
            {#each cartesVisibles as c (c.uid)}
              <li><label class="flex min-h-10 flex-wrap items-center gap-2 text-secondaire"><input type="checkbox" value={c.uid} bind:group={choisies} /> {c.nom}
                <span class="text-muted-foreground">{c.etat === 'absente' ? 'supprimée depuis' : 'différente aujourd\'hui'}</span></label></li>
            {/each}
          </ul>
        </Repliable>
        <div><Button disabled={!choisies.length || restauration || bloque} onclick={remettreFiches}>Remettre {choisies.length || ''} fiche(s) comme dans la sauvegarde</Button></div>
      {/if}
    {/if}
  </section>

  <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5 md:col-span-2" aria-label="Importer un fichier">
    <div>
      <h2 class="text-intertitre font-semibold">Importer un fichier</h2>
      <p class="mt-1 text-secondaire text-muted-foreground">Cartes de contacts, relations LinkedIn, exports Facebook et Instagram : carnet reconnaît le fichier et annonce ce qu'il en fera avant de l'importer. Chaque réseau a aussi son dépôt sur sa fiche, dans <a class="underline underline-offset-3" href="#/connexion">Connexion</a>.</p>
    </div>
    <div><Button variant="outline" disabled={bloque} onclick={() => (importOuvert = true)}>Importer un fichier</Button></div>
  </section>

  <div class="min-w-0 md:col-span-2"><Attentes /></div>

  <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5 md:col-span-2" aria-label="Exceptions">
    <div>
      <h2 class="text-intertitre font-semibold">Exceptions</h2>
      <p class="mt-1 text-secondaire text-muted-foreground">Les manques déclarés « normal pour ce contact » sur une fiche. Retirer une exception fait de nouveau signaler le manque.</p>
    </div>
    {#if !exceptions.length}
      <p class="text-secondaire text-muted-foreground">Aucune exception.</p>
    {:else}
      <Repliable titre="Exceptions déclarées" nombre={exceptions.length}>
        <ul class="flex flex-col">
          {#each exceptions as x (x.uid + x.info)}
            <li class="flex items-center justify-between gap-3 border-t py-2 text-secondaire">
              <span class="min-w-0"><a class="underline underline-offset-3" href={'#/contacts/' + encodeURIComponent(x.uid)}>{x.nom}</a> <span class="text-muted-foreground">— {x.libelle}</span></span>
              <BoutonMaintenu nom="Retirer" onconfirme={() => retirerException(x)} />
            </li>
          {/each}
        </ul>
      </Repliable>
    {/if}
  </section>

  <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5 md:col-span-2" aria-label="Restaurer les réglages">
    <div>
      <h2 class="text-intertitre font-semibold">Restaurer les réglages</h2>
      <p class="mt-1 text-secondaire text-muted-foreground">Reprend les réglages d'une sauvegarde de l'Anneau (seulement les réglages : ni fiches, ni contacts).</p>
    </div>
    {#if rest.dates === null && !rest.message}
      <div><Button variant="outline" onclick={voirSauvegardes} disabled={rest.attente}>Voir les sauvegardes</Button></div>
    {:else}
      {#if rest.dates?.length}
        <Champ label="Sauvegarde du">
          <select class={CHAMP} value={rest.le} onchange={(ev) => choisirDate(ev.currentTarget.value)} disabled={rest.attente}>
            <option value="">Choisir une date…</option>
            {#each rest.dates as d}<option value={d}>{dateCourte(d)}</option>{/each}
          </select>
        </Champ>
      {/if}
      {#if rest.attente}<p class="text-secondaire text-muted-foreground" role="status">Lecture de l'Anneau…</p>{/if}
      {#if rest.message}<p class="text-secondaire" role="status">{rest.message}</p>{/if}
      {#if rest.diff}
        {#if !rest.diff.differences.length}
          <p class="text-secondaire text-muted-foreground">Rien à restaurer : les réglages sont déjà ceux du {dateCourte(rest.le)}.</p>
        {:else}
          <ul class="flex flex-col divide-y rounded-xl border" aria-label="Différences">
            {#each rest.diff.differences as d (d.cle)}
              <li class="flex min-w-0 flex-col gap-0.5 px-3 py-2 text-secondaire">
                <span class="font-medium">{nom(d.cle)}</span>
                <span class="min-w-0 break-words text-muted-foreground">{valeur(d.actuel)} <span aria-hidden="true">→</span><span class="sr-only">devient</span> <span class="text-foreground">{valeur(d.sauve)}</span></span>
              </li>
            {/each}
          </ul>
          <div><Button disabled={rest.attente} onclick={restaurer}>Restaurer ces réglages</Button></div>
        {/if}
      {/if}
      <div><Button variant="outline" onclick={() => (rest = { dates: null, le: '', diff: null, message: '', attente: false })}>Fermer</Button></div>
    {/if}
  </section>

  <div class="min-w-0 md:col-span-2"><Journal bind:this={journal} onchange={() => { lireReglages(); rafraichirContacts(); charger() }} /></div>

  <section class="rounded-2xl border bg-card p-5 md:col-span-2" aria-label="État">
    <h2 class="text-intertitre font-semibold">État</h2>
    <dl class="mt-3 grid gap-x-6 gap-y-2 text-secondaire sm:grid-cols-[auto_1fr]">
      <dt class="text-muted-foreground">Dernière lecture d'iCloud</dt>
      <dd>{e.lecture?.le ? dateHeure(e.lecture.le) : 'jamais'}</dd>
      <dt class="text-muted-foreground">Données</dt>
      <dd>{e.donnees_ecriture ? 'écriture possible' : 'écriture refusée'}</dd>
      <dt class="text-muted-foreground">Écriture</dt>
      <dd>{e.lecture_seule ? 'lecture seule' : 'permise'}</dd>
    </dl>
    {#if e.lecture_seule}
      <p class="mt-2 text-secondaire text-muted-foreground">carnet lit tout mais n'écrit nulle part : ni dans iCloud, ni ailleurs. Les réglages restent modifiables : ils sont à l'appli.</p>
    {/if}
  </section>
</div>

<p class="mt-6 flex items-center justify-between gap-3 md:justify-end text-secondaire text-muted-foreground">
  <Button variant="ghost" class="md:hidden" onclick={onversion} aria-haspopup="dialog" aria-label={`Nouveautés de la version ${version}`}>{NOM_APPLI} {version}</Button>
  <Button variant="outline" onclick={deconnecter}>Se déconnecter</Button>
</p>
{/if}

<Import bind:ouvert={importOuvert} />
