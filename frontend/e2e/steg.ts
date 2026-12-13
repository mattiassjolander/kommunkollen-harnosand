import { expect, type APIRequestContext } from '@playwright/test'
import { API_PORT } from '../playwright.config'

const api = `http://127.0.0.1:${API_PORT}`

/**
 * Ett steg i publiceringsflödet direkt mot API:t (#330): hämtar uppgiften, som en utgivare som öppnar sidan, och
 * skickar med versionen. `vag` är typens adress, till exempel `rattelser`.
 */
export async function steg(
  request: APIRequestContext,
  vag: string,
  id: number,
  namn: 'granskning' | 'publicering' | 'aterkallelse' | 'kassering',
  motivering?: string,
) {
  const alla = await (await request.get(`${api}/api/${vag}`)).json()
  const { versionsmarkor } = alla.find((u: { id: number }) => u.id === id)
  const svar = await request.post(`${api}/api/${vag}/${id}/${namn}`, { data: { versionsmarkor, motivering } })
  expect(svar.ok(), await svar.text()).toBeTruthy()
}
