<script>
  // Dépose un fichier : un BoutonSuivi qui ouvre le sélecteur de fichiers (champ caché), puis `onfichier(fichier)`.
  import Upload from '@lucide/svelte/icons/upload'
  import BoutonSuivi from '$lib/components/BoutonSuivi.svelte'

  let { cle, libelle, accept = '', onfichier, disabled = false } = $props()
  let champ = $state(null)
  function choisi(e) {
    const f = e.currentTarget.files?.[0]
    e.currentTarget.value = ''
    if (f) onfichier(f)
  }
</script>

<BoutonSuivi {cle} {libelle} icone={Upload} {disabled} onclick={() => champ?.click()} />
<input bind:this={champ} type="file" {accept} class="hidden" tabindex="-1" aria-hidden="true" onchange={choisi} />
