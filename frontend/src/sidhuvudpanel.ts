// Panelerna i sidhuvudet (statusraden och notisikonen, #258): bara en är öppen åt gången. En panel som öppnas sätter
// sitt namn här, och de andra stänger sig.
import { ref } from 'vue'

export type Sidhuvudpanel = 'status' | 'nytt'

export const oppenPanel = ref<Sidhuvudpanel | null>(null)
