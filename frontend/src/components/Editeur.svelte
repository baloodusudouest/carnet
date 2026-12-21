<script>
  import { Button } from '$lib/components/ui/button/index.js'
  // Formulaire d'une fiche. Les formats (Prénom NOM, +33 6 …) sont appliqués par carnet à
  // l'aperçu : on peut saisir librement.
  // 2.11.2 : un nom associé se choisit parmi les contacts du carnet, ou s'écrit à la main.
  import { onMount } from 'svelte'
  import { api } from '../lib/api.js'
  // 3.5 : `conjoint` = uid de la fiche du conjoint, choisi sous la date de mariage (« conjoint » écrit sur les deux fiches ;
  // 3.23 : le couple de l'arbre se corrige dans Racines)
  // 3.12.0 (socle 0.13.0) : `erreurs` = { champ: message } rendu par le serveur (« anniversaire », « dates_autres.2 ») ;
  // le message s'écrit sous le champ, qui reçoit aria-invalid ; il part dès qu'on retape dans ce champ.
  let { fiche = $bindable(), conjoint = $bindable(''), erreurs = $bindable({}), groupesConnus = [], uid = '' } = $props()
  const oublier = (cle) => { if (erreurs[cle]) { const { [cle]: _, ...reste } = erreurs; erreurs = reste } }

  let connus = $state([])            // noms du carnet, proposés pendant la saisie d'un nom associé
  let contacts = $state([])          // 3.5 : { uid, nom } pour choisir le conjoint
  onMount(async () => {
    try {
      contacts = (await api.get('/api/contacts')).filter((c) => c.nom)
      connus = [...new Set(contacts.map((c) => c.nom))]
    } catch { connus = []; contacts = [] }
    nomConjoint = contacts.find((c) => c.uid === conjoint)?.nom || ''
  })
  // 3.5 : conjoint tapé ou choisi dans la liste ; un nom porté par une seule autre fiche la désigne
  let nomConjoint = $state('')
  const LIENS_CONJOINT = ['conjoint', 'partenaire', 'mari', 'épouse']
  const cleNom = (s) => (s || '').toLocaleLowerCase('fr').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, ' ').trim()
  const trouves = $derived(nomConjoint.trim() ? contacts.filter((c) => c.uid !== uid && cleNom(c.nom) === cleNom(nomConjoint)) : [])
  function choisirConjoint() {
    conjoint = trouves.length === 1 ? trouves[0].uid : ''
    if (conjoint) {
      const deja = (fiche.noms_associes || []).some((n) => cleNom(n.valeur) === cleNom(trouves[0].nom))
      if (!deja) fiche.noms_associes = [...(fiche.noms_associes || []), { valeur: trouves[0].nom, type: 'conjoint' }]
    }
  }
  const aConjointNomme = $derived((fiche.noms_associes || []).some((n) => LIENS_CONJOINT.includes(n.type) && n.valeur))
  const soi = $derived([fiche.prenom, fiche.nom].filter(Boolean).join(' ').toLocaleLowerCase('fr'))
  const proposes = $derived(connus.filter((n) => n.toLocaleLowerCase('fr') !== soi))

  // 2.24 : les types sont ceux de la fiche de l'iPhone ; un libellé écrit à la main sur l'iPhone reste proposé
  const TYPES = {
    telephones: ['mobile', 'domicile', 'travail', 'bureau', 'principal', 'école', 'apple watch', 'fax domicile', 'fax travail', 'pager', 'autre'],
    courriels: ['domicile', 'travail', 'école', 'autre'],
    adresses: ['domicile', 'travail', 'école', 'autre'],
    sites: ['site', 'domicile', 'travail', 'école', 'linkedin', 'facebook', 'instagram', 'x', 'tiktok', 'telegram', 'whatsapp', 'signal', 'flickr', 'myspace', 'sina weibo', 'autre'],
    noms_associes: ['conjoint', 'partenaire', 'mari', 'épouse', 'mère', 'père', 'parent', 'enfant', 'fils', 'fille', 'frère', 'sœur', 'frère ou sœur', 'ami', 'assistant', 'responsable', 'autre'],
    messageries: ['Skype', 'MSN', 'GoogleTalk', 'Facebook', 'AIM', 'Yahoo', 'ICQ', 'Jabber'],
    dates_autres: ['anniversaire (Apple)', 'autre'],
  }
  const typesDe = (cle, actuel) => TYPES[cle].includes(actuel) || !actuel ? TYPES[cle] : [...TYPES[cle], actuel]
  const MULTIPLES = [
    { cle: 'telephones', nom: 'Téléphones', vide: { valeur: '', type: 'mobile' }, saisie: 'tel' },
    { cle: 'courriels', nom: 'Courriels', vide: { valeur: '', type: 'domicile' }, saisie: 'email' },
    { cle: 'sites', nom: 'Sites et réseaux', vide: { valeur: '', type: 'site' }, saisie: 'url' },
    { cle: 'dates_autres', nom: 'Dates', vide: { valeur: '', type: 'autre' }, saisie: 'text' },
    { cle: 'noms_associes', nom: 'Noms associés', vide: { valeur: '', type: 'conjoint' }, saisie: 'text' },
    { cle: 'messageries', nom: 'Messageries instantanées', vide: { valeur: '', type: 'Skype' }, saisie: 'text' },
  ]
  // Comme sur l'iPhone : les champs courants sont toujours là, les autres s'ajoutent par « Ajouter un champ »
  // et restent visibles dès qu'ils sont remplis. Même ordre que sur l'iPhone.
  const CHAMPS = [['titre', 'Titre', 0], ['prenom', 'Prénom', 1], ['prononciation_prenom', 'Prénom phonétique', 0],
                  ['dire_prenom', 'Prononciation du prénom', 0], ['second_prenom', 'Second prénom', 0],
                  ['phonetique_second_prenom', 'Second prénom phonétique', 0], ['nom', 'Nom', 1],
                  ['prononciation_nom', 'Nom de famille phonétique', 0], ['dire_nom', 'Prononciation du nom', 0],
                  ['nom_naissance', 'Nom de naissance', 0], ['suffixe', 'Suffixe', 0], ['surnom', 'Surnom', 0],
                  ['societe', 'Société', 1], ['phonetique_societe', 'Nom de société phonétique', 0],
                  ['service', 'Service', 0], ['fonction', 'Fonction', 1], ['anniversaire', 'Anniversaire', 1], ['fete', 'Fête', 1],
                  ['mariage', 'Mariage ou PACS', 1], ['deces', 'Décès', 1]]
  let ajoutes = $state([])           // champs sortis du menu pendant cette modification
  const simples = $derived(CHAMPS.filter(([cle, , toujours]) => toujours || fiche[cle] || ajoutes.includes(cle)))
  const aAjouter = $derived(CHAMPS.filter(([cle, , toujours]) => !toujours && !fiche[cle] && !ajoutes.includes(cle)))
  function ajouterChamp(ev) {
    const cle = ev.currentTarget.value
    ev.currentTarget.value = ''
    if (cle) { fiche[cle] = fiche[cle] || ''; ajoutes = [...ajoutes, cle] }
  }
  const AIDES = { anniversaire: '15/03/1985, ou 15/03/1900 sans année', fete: '15/08 — vide : celle du calendrier',
                  mariage: '12/06/2010', deces: '02/01/2020', dire_prenom: 'Comme on le dit', service: 'Au sein de la société',
                  titre: 'Dr, Me, Pr…', suffixe: 'Jr, fils…', nom_naissance: 'Avant le mariage' }

  function ajouter(cle, vide) { fiche[cle] = [...(fiche[cle] || []), { ...vide }] }
  function retirer(cle, i) { fiche[cle] = fiche[cle].filter((_, j) => j !== i) }
  function basculer(g) {
    const actuels = new Set(fiche.groupes || [])
    actuels.has(g) ? actuels.delete(g) : actuels.add(g)
    fiche.groupes = [...actuels].sort()
  }
</script>

<div class="editeur">
  <div class="simples">
    {#each simples as [champ, nom] (champ)}
      <label class:large={champ === 'societe' || champ === 'fonction'}>
        <span class="discret">{nom}</span>
        <input bind:value={fiche[champ]} placeholder={AIDES[champ] || ''} oninput={() => oublier(champ)}
               aria-invalid={erreurs[champ] ? 'true' : undefined} aria-describedby={erreurs[champ] ? `erreur-${champ}` : undefined}
               autocomplete="off" autocapitalize={['prenom', 'nom', 'second_prenom', 'nom_naissance'].includes(champ) ? 'words' : 'sentences'} />
        {#if erreurs[champ]}<span id={`erreur-${champ}`} class="erreur-champ">{erreurs[champ]}</span>{/if}
      </label>
      {#if champ === 'mariage' && (fiche.mariage || '').trim()}
        <!-- 3.5 : choisir le conjoint (« conjoint » sur les deux fiches) ; 3.23 : le couple de l'arbre, dans Racines -->
        <label class="conjoint">
          <span class="discret">Conjoint (fiche du carnet)</span>
          <input bind:value={nomConjoint} list="noms-du-carnet" placeholder="Choisir dans le carnet" autocomplete="off"
                 autocapitalize="words" onchange={choisirConjoint} onblur={choisirConjoint} aria-describedby="aide-conjoint" />
          <span id="aide-conjoint" class="discret petit">
            {#if conjoint}« conjoint » sera écrit sur les deux fiches. Dans l'arbre, le couple se corrige dans Racines.
            {:else if nomConjoint.trim() && trouves.length > 1}Plusieurs fiches portent ce nom : choisis-en une dans la liste.
            {:else if nomConjoint.trim()}Aucune fiche de ce nom : la date reste sur cette fiche seulement.
            {:else if aConjointNomme}Un conjoint est déjà noté plus bas (noms associés) ; choisis-le ici pour l'écrire sur les deux fiches.
            {:else}Sans conjoint, la date reste sur cette fiche seulement.{/if}
          </span>
        </label>
      {/if}
    {/each}
    {#if aAjouter.length}
      <label class="ajout-champ">
        <span class="discret">Ajouter un champ</span>
        <select onchange={ajouterChamp} aria-label="Ajouter un champ">
          <option value="">Choisir…</option>
          {#each aAjouter as [cle, nom]}<option value={cle}>{nom}</option>{/each}
        </select>
      </label>
    {/if}
  </div>

  {#each MULTIPLES as m}
    <fieldset>
      <legend class="discret">{m.nom}</legend>
      {#each fiche[m.cle] || [] as item, i}
        <div class="rangee">
          {#if m.cle === 'dates_autres'}
            <input type="text" bind:value={item.type} aria-label="Libellé de la date" list="libelles-de-date"
                   placeholder="Libellé" autocomplete="off" />
          {:else}
            <select bind:value={item.type} aria-label="Type">
              {#each typesDe(m.cle, item.type) as t}<option value={t}>{t}</option>{/each}
            </select>
          {/if}
          {#if m.cle === 'dates_autres'}
            <input type="text" bind:value={item.valeur} aria-label="Date" placeholder="15/03/1985, ou 15/03 sans année" autocomplete="off"
                   oninput={() => oublier(`dates_autres.${i}`)} aria-invalid={erreurs[`dates_autres.${i}`] ? 'true' : undefined}
                   aria-describedby={erreurs[`dates_autres.${i}`] ? `erreur-dates_autres-${i}` : undefined} />
          {:else if m.cle === 'noms_associes'}
            <input type="text" bind:value={item.valeur} aria-label={m.nom} list="noms-du-carnet"
                   placeholder="Choisir dans le carnet, ou écrire" autocomplete="off" autocapitalize="words" />
          {:else}
            <input type={m.saisie} bind:value={item.valeur} aria-label={m.nom} />
          {/if}
          <Button variant="outline" class="ed-retirer retirer" onclick={() => retirer(m.cle, i)} aria-label="Retirer">✕</Button>
          {#if m.cle === 'dates_autres' && erreurs[`dates_autres.${i}`]}
            <span id={`erreur-dates_autres-${i}`} class="erreur-champ rangee-erreur">{erreurs[`dates_autres.${i}`]}</span>
          {/if}
        </div>
      {/each}
      <Button variant="outline" class="ed-ajouter ajouter" onclick={() => ajouter(m.cle, m.vide)}>Ajouter</Button>
    </fieldset>
  {/each}

  <datalist id="libelles-de-date">{#each TYPES.dates_autres as t}<option value={t}></option>{/each}</datalist>
  <datalist id="noms-du-carnet">{#each proposes as n}<option value={n}></option>{/each}</datalist>

  <fieldset>
    <legend class="discret">Adresses</legend>
    {#each fiche.adresses || [] as a, i}
      <div class="adresse">
        <select bind:value={a.type} aria-label="Type">{#each typesDe('adresses', a.type) as t}<option value={t}>{t}</option>{/each}</select>
        <input bind:value={a.rue} placeholder="Rue" aria-label="Rue" />
        <div class="ville">
          <input bind:value={a.cp} placeholder="Code postal" aria-label="Code postal" inputmode="numeric" />
          <input bind:value={a.ville} placeholder="Ville" aria-label="Ville" />
        </div>
        <input bind:value={a.pays} placeholder="Pays" aria-label="Pays" />
        <Button variant="outline" class="ed-retirer retirer" onclick={() => retirer('adresses', i)}>Retirer cette adresse</Button>
      </div>
    {/each}
    <Button variant="outline" class="ed-ajouter ajouter" onclick={() => ajouter('adresses', { rue: '', cp: '', ville: '', region: '', pays: '', type: 'domicile' })}>Ajouter</Button>
  </fieldset>

  <fieldset>
    <legend class="discret">Groupes</legend>
    <div class="groupes">
      {#each [...new Set([...groupesConnus, ...(fiche.groupes || [])])] as g}
        <Button variant="ghost" class="ed-pastille pastille h-auto min-h-(--hauteur-bouton) whitespace-normal" aria-pressed={(fiche.groupes || []).includes(g)} onclick={() => basculer(g)}>{g}</Button>
      {/each}
    </div>
  </fieldset>

  <label><span class="discret">Notes</span><textarea rows="4" bind:value={fiche.notes}></textarea></label>
</div>

<style>
  .editeur { display: grid; gap: 1rem; }
  .simples { display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem 0.75rem; }
  label { display: grid; gap: 0.25rem; }
  fieldset { display: grid; gap: 0.5rem; }
  legend { margin-bottom: 0.25rem; }
  .rangee { display: grid; grid-template-columns: 8.5rem 1fr auto; gap: 0.5rem; }
  :global(.ed-retirer) { padding: 0 0.75rem; color: var(--color-mine); }
  :global(.ed-ajouter) { justify-self: start; }
  .adresse { display: grid; gap: 0.5rem; padding: 0.5rem; border: 1px solid var(--color-couture); border-radius: 8px; }
  .ville { display: grid; grid-template-columns: 7rem 1fr; gap: 0.5rem; }
  .groupes { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .conjoint { grid-column: 1 / -1; }
  /* 3.12.0 : l'erreur sous le champ en cause (socle 0.13.0) */
  .erreur-champ { color: var(--color-alerte); font-size: var(--text-petit); }
  .rangee-erreur { grid-column: 1 / -1; }
  input[aria-invalid="true"] { border-color: var(--color-alerte); }
  @media (max-width: 30rem) {
    .simples { grid-template-columns: 1fr; }
    .rangee { grid-template-columns: 7.5rem 1fr auto; }
  }
</style>
