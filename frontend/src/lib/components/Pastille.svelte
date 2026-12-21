<script>
  // Pastille de filtre ou de choix (aria-pressed) : un Button de la famille neutre, arrondi, qui s'éclaire quand il est
  // pressé. Rien d'autre qu'un habillage du Button commun (une appli ne dessine pas son propre bouton).
  import { Button } from '$lib/components/ui/button/index.js'
  import { cn } from '$lib/utils.js'
  let { class: classe = '', children, ...reste } = $props()
</script>

<Button variant="outline" size="sm" class={cn('rounded-full aria-pressed:bg-primary/15 aria-pressed:text-foreground', classe)} {...reste}>{@render children?.()}</Button>
