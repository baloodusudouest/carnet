<script>
  // Réseaux (Connexion, 3.26.0) : ce qui est propre à un réseau, SOUS sa fiche : dépôt de l'archive ou du fichier,
  // connexion (LinkedIn, Telegram), personnes lues sans fiche. Chaque rapprochement arrive dans « À traiter » :
  // rien n'est lié sans toi. Les archives sont lues en mémoire puis oubliées : rien n'est gardé sur le NAS.
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Champ from '$lib/components/Champ.svelte'
  import BoutonFichier from '$lib/components/BoutonFichier.svelte'
  import ListeNonLies from '../../components/ListeNonLies.svelte'
  import { dire, erreur, etat as global, rafraichirAccueil, rafraichirContacts } from '$lib/etat.svelte.js'
  import { envoyer, occupe, resumeImport } from '$lib/suivi.svelte.js'

  let { reseau, lectureSeule = false, onchange = () => {} } = $props()   // « linkedin » | « telegram » | « facebook » | « instagram »
  let e = $state(null)
  let attente = $state('')
  let adresseLinkedin = $state('')
  let tg = $state({ telephone: '', code: '', mdp: '', etape: 'telephone' })
  const bloque = $derived(lectureSeule || !!attente || occupe() || global.accueil?.tache?.etat === 'en_cours')
  const CHAMP = 'h-(--hauteur-bouton) min-w-0 rounded-lg border border-input bg-card px-3 text-courant outline-none focus:border-ring'

  async function charger() { try { e = await api.get('/api/etat') } catch (err) { erreur(err) } }
  async function lancer(nom, chemin, corps, message) {
    attente = nom
    try {
      const r = await api.post(chemin, corps)
      if (message) dire(typeof message === 'function' ? message(r) : message)
      await rafraichirAccueil()
      setTimeout(() => { charger(); onchange() }, 1500)
      return r
    } catch (err) { erreur(err) } finally { attente = '' }
  }
  async function importerFichier(cle, f) {
    try { dire(resumeImport(await envoyer(cle, f, cle))); rafraichirAccueil(); charger(); onchange() } catch (err) { erreur(err) }
  }
  async function linkedinConnecter() {
    const r = await lancer('linkedin', '/api/linkedin/autorisation', {})
    if (r) window.open(r.url, '_blank', 'noopener')
  }
  async function linkedinCode() {
    await lancer('linkedin', '/api/linkedin/code', { adresse: adresseLinkedin },
      (r) => `LinkedIn : ${r.rattachees} relations reconnues, ${r.proposees} changement(s) à traiter.`)
    adresseLinkedin = ''
  }
  async function rattacherReseau(service, x, uid) {
    try {
      const r = await api.post(`/api/reseaux/${service}/rattacher`, { ext_id: x.ext_id, uid })
      dire(`${x.nom} rattaché.`, { jeton: r?.jeton || null }); charger(); rafraichirContacts()
    } catch (err) { erreur(err); throw err }
  }
  async function linkedinRattacher(url, uid) {
    try { await api.post('/api/linkedin/rattacher', { url, uid }); dire(uid ? 'Relation rattachée.' : 'Relation détachée.'); charger() }
    catch (err) { erreur(err) }
  }
  async function telegramCode() {
    const r = await lancer('telegram', '/api/telegram/code', { telephone: tg.telephone }, 'Code envoyé dans Telegram.')
    if (r) tg.etape = 'code'
  }
  async function telegramImport() {
    const r = await lancer('telegram', '/api/telegram/import', { code: tg.code, mot_de_passe: tg.mdp })
    if (!r) return
    if (r.mot_de_passe) { tg.etape = 'mdp'; dire('Telegram demande ton mot de passe de double vérification.'); return }
    dire(`Telegram : ${r.lues} contact(s) lu(s), ${r.proposees} rattachement(s) proposé(s) dans « À traiter ».`)
    tg = { telephone: '', code: '', mdp: '', etape: 'telephone' }
  }
  async function telegramAbandon() {
    await lancer('telegram', '/api/telegram/abandon', {}, 'Connexion à Telegram abandonnée.')
    tg = { telephone: '', code: '', mdp: '', etape: 'telephone' }
  }
  const detailLu = (x) => [x.pseudo && x.pseudo !== x.nom && '@' + x.pseudo, x.telephone].filter(Boolean).join(', ')
  onMount(charger)
</script>

{#if e}
<div class="mt-4 flex min-w-0 flex-col gap-3 rounded-2xl border bg-card p-5" data-extras="reseau">
  {#if reseau === 'linkedin'}
    <h2 class="text-intertitre font-semibold">Relations LinkedIn</h2>
    <p class="text-secondaire text-muted-foreground">Tes relations par l'API de portabilité, ou le fichier Connections.csv de l'export LinkedIn. Seuls les changements de poste ou de société remontent dans « À traiter ».</p>
    <div><BoutonFichier cle="linkedin_csv" libelle="Déposer Connections.csv" accept=".csv,text/csv" disabled={bloque} onfichier={(f) => importerFichier('linkedin_csv', f)} /></div>
    {#if e.linkedin.api}
      <div class="flex flex-wrap gap-2">
        <Button variant="outline" disabled={bloque} onclick={linkedinConnecter}>Se connecter à LinkedIn</Button>
        {#if e.linkedin.en_attente}<Button variant="outline" disabled={bloque} onclick={() => lancer('linkedin', '/api/linkedin/reessayer', {}, (r) => `${r.rattachees} relations reconnues.`)}>Réessayer</Button>{/if}
      </div>
      <Champ label="Adresse de retour de LinkedIn, collée ici">
        <div class="flex flex-wrap items-center gap-2">
          <input class={CHAMP + ' flex-1'} bind:value={adresseLinkedin} placeholder="https://localhost/carnet-linkedin?code=…" />
          <Button variant="outline" disabled={!adresseLinkedin || bloque} onclick={linkedinCode}>Importer</Button>
        </div>
      </Champ>
    {/if}
    <ListeNonLies titre="Relations sans fiche" items={e.linkedin.sans_contact} cle={(r) => r.url}
                  detail={(r) => [r.fonction, r.societe].filter(Boolean).join(', ')}
                  rattacher={(r, uid) => linkedinRattacher(r.url, uid)} detacher={(r) => linkedinRattacher(r.url, null)} />
  {:else if reseau === 'telegram'}
    <h2 class="text-intertitre font-semibold">Contacts Telegram</h2>
    {#if !e.telegram.configure}
      <p class="text-secondaire text-muted-foreground">Telegram n'est pas relié : la fiche ci-dessus dit ce qu'il manque.</p>
    {:else if tg.etape === 'telephone'}
      <Champ label="Ton numéro Telegram">
        <div class="flex flex-wrap items-center gap-2">
          <input class={CHAMP + ' flex-1'} type="tel" bind:value={tg.telephone} placeholder="+33 6 12 34 56 78" autocomplete="tel" />
          <Button variant="outline" disabled={!tg.telephone || bloque} onclick={telegramCode}>Recevoir le code</Button>
        </div>
      </Champ>
    {:else}
      <Champ label="Code reçu dans Telegram">
        <div class="flex flex-wrap items-center gap-2">
          <input class={CHAMP + ' flex-1'} inputmode="numeric" bind:value={tg.code} autocomplete="one-time-code" />
          {#if tg.etape === 'mdp'}<input class={CHAMP} type="password" bind:value={tg.mdp} aria-label="Mot de passe Telegram" placeholder="Mot de passe Telegram" autocomplete="off" />{/if}
          <Button disabled={!tg.code || (tg.etape === 'mdp' && !tg.mdp) || bloque} onclick={telegramImport}>Importer</Button>
          <Button variant="outline" disabled={!!attente} onclick={telegramAbandon}>Abandonner</Button>
        </div>
      </Champ>
    {/if}
    {#if e.telegram.configure}<p class="text-secondaire text-muted-foreground">Import ponctuel : carnet lit tes contacts Telegram puis se déconnecte. La session n'est ni gardée ni sauvegardée.</p>{/if}
    <ListeNonLies titre="Importés de Telegram sans fiche" charger={() => api.get('/api/reseaux/telegram/non-lies')} detail={detailLu}
                  rattacher={(x, uid) => rattacherReseau('telegram', x, uid)} />
  {:else if reseau === 'facebook'}
    <h2 class="text-intertitre font-semibold">Amis Facebook</h2>
    <p class="text-secondaire text-muted-foreground">Compte Meta, Vos informations et autorisations, Exporter vos informations : choisis seulement Contacts, Ami(e)s (et Followers si tu veux), au format JSON. Dépose le .zip tel quel, ou seulement le fichier des amis si tu l'as décompressé. Facebook ne donne que les noms : un ami est proposé quand son nom désigne une seule fiche.</p>
    <div><BoutonFichier cle="facebook" libelle="Déposer l'export Facebook" accept=".zip,.json,application/zip,application/json" disabled={bloque} onfichier={(f) => importerFichier('facebook', f)} /></div>
    <ListeNonLies titre="Importés de Facebook sans fiche" charger={() => api.get('/api/reseaux/facebook/non-lies')} detail={detailLu}
                  rattacher={(x, uid) => rattacherReseau('facebook', x, uid)} />
  {:else if reseau === 'instagram'}
    <h2 class="text-intertitre font-semibold">Abonnements Instagram</h2>
    <p class="text-secondaire text-muted-foreground">Dans Instagram : Paramètres, Espace Comptes, Télécharger tes informations, format JSON, « Abonnés et abonnements ». Seuls les pseudos sont lus. L'archive est lue en mémoire puis oubliée.</p>
    <div><BoutonFichier cle="instagram" libelle="Déposer l'export Instagram" accept=".zip,.json,application/zip,application/json" disabled={bloque} onfichier={(f) => importerFichier('instagram', f)} /></div>
    <ListeNonLies titre="Importés d'Instagram sans fiche" charger={() => api.get('/api/reseaux/instagram/non-lies')} detail={detailLu}
                  rattacher={(x, uid) => rattacherReseau('instagram', x, uid)} />
  {/if}
</div>
{/if}
