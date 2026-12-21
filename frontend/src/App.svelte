<script>
  // Navigation commune aux applis (charte 0.17.0, format.md § 1) : rail à gauche sur PC (l'icône de carnet, son nom, la
  // version en bas), barre d'icônes collée en bas sur iPhone (lib/components/Rail.svelte). Ordre : « À traiter » en
  // premier (avec son nombre : seulement ce qui attend une décision), les écrans de travail (Contacts, Groupes, Photos), puis
  // « Connexion » et « Réglages » en dernier. carnet s'ouvre sur Contacts (ECRAN_PRINCIPAL, lib/config.js) quand l'adresse est
  // vide ; une adresse précise (#/reglages, #/a-traiter?tuile=…, un lien de l'Anneau) ouvre toujours l'écran demandé.
  import { onMount } from 'svelte'
  import ListTodo from '@lucide/svelte/icons/list-todo'
  import BookUser from '@lucide/svelte/icons/book-user'
  import Users from '@lucide/svelte/icons/users'
  import Image from '@lucide/svelte/icons/image'
  import Network from '@lucide/svelte/icons/network'
  import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal'
  import { api } from './lib/api.js'
  import { NOM_APPLI, ICONE_APPLI } from './lib/config.js'
  import { etat, annuler, rafraichirAccueil, rafraichirContacts } from './lib/etat.svelte.js'
  import { tache } from './lib/suivi.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Rail from '$lib/components/Rail.svelte'
  import Changelog from '$lib/components/Changelog.svelte'
  import Connexion from './pages/Connexion.svelte'
  import ATraiter from './pages/ATraiter.svelte'
  import Contacts from './pages/Contacts.svelte'
  import Fiche from './pages/Fiche.svelte'
  import Fusion from './pages/Fusion.svelte'
  import EcranConnexion from './pages/EcranConnexion.svelte'
  import Groupes from './pages/Groupes.svelte'
  import Photos from './pages/Photos.svelte'
  import Reglages from './pages/Reglages.svelte'

  // Menu : À traiter, puis le travail de l'appli, puis Connexion et Réglages
  const onglets = [
    { page: 'a-traiter', nom: 'À traiter', icone: ListTodo },
    { page: 'contacts', nom: 'Contacts', icone: BookUser },
    { page: 'groupes', nom: 'Groupes', icone: Users },
    { page: 'photos', nom: 'Photos', icone: Image },
    { page: 'connexion', nom: 'Connexion', icone: Network },
    { page: 'reglages', nom: 'Réglages', icone: SlidersHorizontal },
  ]
  // Une adresse qui n'est pas un onglet éclaire celui d'où l'on vient : « #/fusion » → À traiter, « #/completer » → Contacts
  // (« #/etat » : ancienne adresse, avant la 2.9, envoyée vers Connexion).
  const ONGLET_DE = { fusion: 'a-traiter', completer: 'contacts', etat: 'connexion' }
  const actif = $derived(ONGLET_DE[etat.route.page] ?? etat.route.page)
  // Le nombre du rail : seulement ce qui attend une décision (À traiter), plus le dossier de données quand il refuse l'écriture
  const compte = $derived((etat.accueil?.a_traiter?.total ?? 0) + (etat.accueil && etat.accueil.donnees_ecriture === false ? 1 : 0))
  const entrees = $derived(onglets.map((o) => (o.page === 'a-traiter' && compte > 0 ? { ...o, compteur: compte > 99 ? '99+' : compte } : o)))
  let version = $state('')
  let changelog = $state(false)
  let retourFocus = $state(null)
  function ouvrirChangelog() { retourFocus = document.activeElement; changelog = true }

  // 3.3 : geste d'une fiche commune → route existante POST /api/connexion/{clé}/synchroniser (opération de fond
  // suivie par /api/accueil), puis l'écran de travail relit son état. La phrase rendue s'affiche sous la fiche.
  // 3.26.0 : « Arbre (Racines) » et « Racines » ne font plus qu'une fiche (« racines »).
  const CLES = { icloud: 'icloud', immich: 'immich', racines: 'arbre', 'synology-contacts': 'synology',
                 'kit-urgence': 'kit', 'coffre-contacts': 'contacts', nominatim: 'lieux' }
  let connexionEcran = $state(null)
  async function geste(service) {
    const cle = CLES[service.id]
    if (!cle) throw new Error('Ce service n\'a pas de geste dans carnet.')
    const fini = await tache('synchro', `/api/connexion/${cle}/synchroniser`, {}, 'synchro')
    const t = etat.accueil?.tache
    await Promise.all([rafraichirContacts(), rafraichirAccueil(), connexionEcran?.relire()])
    if (!fini || t?.etat === 'erreur') throw new Error(t?.message || 'L\'opération a échoué.')
    return t?.nom === 'synchro' && t.message ? t.message : 'Fait.'
  }

  async function demarrer() {
    const s = await api.get('/api/session')
    etat.connecte = s.connecte
    version = s.version || ''
    if (s.connecte) { await rafraichirAccueil(); rafraichirContacts() }
  }
  async function deconnecter() {
    try { await api.post('/api/deconnexion') } catch { /* déjà déconnecté */ }
    etat.connecte = false
  }

  onMount(() => {
    demarrer()
    let id
    const boucle = async () => {
      if (etat.connecte) await rafraichirAccueil()
      id = setTimeout(boucle, etat.accueil?.tache?.etat === 'en_cours' ? 3000 : 60000)
    }
    id = setTimeout(boucle, 3000)
    return () => clearTimeout(id)
  })

  // 3.8.1 : iOS 26 laisse parfois la page décalée après la fermeture du clavier (visualViewport.offsetTop ≠ 0).
  // Le document ne défile jamais sur iPhone (coquille), donc on le remet simplement en haut.
  // 3.8.2 : en appli d'écran d'accueil, iOS garde aussi la hauteur réduite par le clavier (innerHeight et 100dvh
  // restent bas : bande vide sous la barre). Cacher puis remontrer la coquille force WebKit à remesurer
  // (contournement décrit par cederhook, dev.to) ; la position de la liste est rendue telle quelle.
  let hauteurMax = window.innerHeight
  function noterHauteur() { hauteurMax = Math.max(hauteurMax, window.innerHeight) }
  function remesurer() {
    if (etat.large || hauteurMax - window.innerHeight <= 4) return
    const cadre = document.querySelector('.cadre')
    const zone = document.querySelector('main.contenu')
    if (!cadre) return
    const haut = zone ? zone.scrollTop : 0
    cadre.style.display = 'none'
    void cadre.offsetHeight
    cadre.style.display = ''
    if (zone) zone.scrollTop = haut
  }
  function recaler() {
    setTimeout(() => {
      if (etat.large) return
      if (window.scrollY || (window.visualViewport && window.visualViewport.offsetTop)) window.scrollTo(0, 0)
      remesurer()
    }, 140)
  }
</script>

<!-- Un fichier lâché hors d'une zone de dépôt ne doit pas ouvrir le fichier à la place de carnet -->
<svelte:window ondragover={(e) => e.preventDefault()} ondrop={(e) => e.preventDefault()} onfocusout={recaler} onresize={noterHauteur} />

{#if etat.connecte === false}
  <Connexion onconnecte={demarrer} />
{:else if etat.connecte}
  <!-- iPhone : bande opaque sous l'heure et la batterie, rien ne défile dessous -->
  <div class="haut-securise" aria-hidden="true"></div>
  <div class="cadre" inert={changelog}>
    <Rail nom={NOM_APPLI} icone={ICONE_APPLI} {entrees} liens={[]} page={actif} {version} onversion={ouvrirChangelog} />

    <main class="contenu">
      {#if etat.accueil?.lecture_seule}
        <p class="lecture-seule" role="status"><strong>Mode lecture seule.</strong> carnet lit et calcule, mais n'écrit ni dans iCloud, ni dans Immich, Synology ou le kit (l'arbre, carnet ne l'écrit jamais).</p>
      {/if}
      {#if etat.accueil?.tache?.etat === 'en_cours'}
        <p class="tache" role="status">{etat.accueil.tache.message}</p>
      {/if}
      {#if etat.route.page === 'contacts' && etat.large}
        <Contacts selection={etat.route.args[0] || null} />
      {:else if etat.route.page === 'contacts' && etat.route.args[0]}
        {#key etat.route.args[0]}<Fiche uid={etat.route.args[0]} />{/key}
      {:else if etat.route.page === 'contacts'}
        <Contacts />
      {:else if etat.route.page === 'fusion'}
        <Fusion a={etat.route.args[0]} b={etat.route.args[1]} />
      {:else if etat.route.page === 'photos'}
        <Photos />
      {:else if etat.route.page === 'reglages'}
        <Reglages {version} {deconnecter} onversion={ouvrirChangelog} />
      {:else if etat.route.page === 'groupes'}
        <Groupes />
      {:else if etat.route.page === 'connexion' || etat.route.page === 'etat'}
        <EcranConnexion bind:this={connexionEcran} lectureSeule={!!etat.accueil?.lecture_seule} ongeste={geste}
                        ondeconnecte={() => (etat.connecte = false)} />
      {:else if etat.route.page === 'completer'}
        <ATraiter mode="completer" />
      {:else}
        <ATraiter />
      {/if}
    </main>
  </div>

  {#if etat.message}
    <div class="message" class:erreur={etat.message.erreur} role={etat.message.erreur ? 'alert' : 'status'}>
      <span>{etat.message.texte}</span>
      {#if etat.message.jeton}
        <Button variant="outline" onclick={() => { const j = etat.message.jeton; etat.message = null; annuler(j) }}>Annuler</Button>
      {/if}
    </div>
  {/if}
  <Changelog ouvert={changelog} retour={retourFocus} onferme={() => (changelog = false)} />
{/if}

<style>
  .cadre { min-height: 100dvh; }
  .contenu {
    padding: calc(0.75rem + env(safe-area-inset-top)) max(1rem, env(safe-area-inset-right)) calc(5.5rem + env(safe-area-inset-bottom))
             max(1rem, env(safe-area-inset-left));
    max-width: 72rem; margin: 0 auto;
  }
  .haut-securise { position: fixed; z-index: 25; top: 0; left: 0; right: 0; height: env(safe-area-inset-top); background: var(--color-cuir); }
  .lecture-seule { margin-bottom: 0.75rem; padding: 0.5rem 0.75rem; border: 1px solid var(--color-onglet); border-radius: 8px; color: var(--color-papier); }
  .tache { margin-bottom: 0.75rem; padding: 0.5rem 0.75rem; border-left: 3px solid var(--color-onglet); color: var(--color-mine); }
  .message {
    position: fixed; z-index: 30; left: 1rem; right: 1rem; bottom: calc(4.6rem + env(safe-area-inset-bottom));
    display: flex; align-items: center; justify-content: space-between; gap: 1rem;
    max-width: 34rem; margin: 0 auto; padding: 0.5rem 0.5rem 0.5rem 1rem; border-radius: 10px;
    background: var(--color-reliure); border: 1px solid var(--color-tranche); box-shadow: 0 8px 24px var(--color-ombre);
  }
  .message.erreur { border-color: var(--color-tranche); }
  @media (max-width: 899px) {
    /* 3.8.1 (05/12/2026) : coquille d'appli sur iPhone. Le document ne défile plus ; seul .contenu défile et la barre
       est le dernier élément d'une colonne de 100dvh, plus une position fixe. Safari d'iOS 26 décale les éléments
       fixés en bas (bottom: 0) quand sa barre se replie ou après la fermeture du clavier (visualViewport.offsetTop
       non remis à zéro) : la barre flottait au milieu de l'écran malgré la 3.3.2. Le Rail commun est fixé par ses
       classes : ici, sur iPhone, on le remet dans le flux (la CSS de l'appli passe devant les utilitaires). */
    :global(html:has(.cadre)), :global(body:has(.cadre)) { height: 100%; overflow: hidden; overscroll-behavior: none; }
    .cadre { height: 100dvh; min-height: 0; display: flex; flex-direction: column; overflow: hidden; }
    .cadre > :global(nav) { position: relative; inset: auto; order: 2; flex: none; width: auto; }
    .contenu {
      flex: 1 1 auto; min-height: 0; width: 100%; overflow-x: hidden; overflow-y: auto; overscroll-behavior: contain;
      padding-top: 0; padding-bottom: 1.5rem;
    }
    /* 3.8.2 : la marge du haut est un élément, plus un padding de la zone qui défile. Safari compte le padding du
       conteneur dans l'accroche des éléments collants : l'en-tête des contacts se collait ~110 pt sous le haut,
       et la liste passait au-dessus de lui. */
    .contenu::before { content: ''; display: block; height: calc(0.75rem + env(safe-area-inset-top)); }
  }
  @media (min-width: 900px) {
    .contenu { margin-left: 13rem; padding: 1.75rem 2.5rem 3rem; max-width: none; }
    .message { bottom: 1.5rem; left: 14rem; }
  }
</style>
