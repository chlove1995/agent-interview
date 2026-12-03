import { opcpay } from 'opcpay'
import { readFileSync } from 'node:fs'

const sdk = new opcpay()
const { operation, input } = JSON.parse(readFileSync(0, 'utf8'))
const operations = {
  product: () => sdk.product(),
  capabilities: () => sdk.capabilities(),
  access: () => sdk.access(input.userId),
  purchase: () => sdk.purchase(input),
  purchase_entry: () => sdk.purchaseQuery(input.userId, input.idempotencyKey),
  transaction: () => sdk.transactionQuery(input),
  consume: () => sdk.consume(input),
  consumption: () => sdk.consumption(input.userId, input.idempotencyKey),
}
try {
  const data = await operations[operation]()
  process.stdout.write(JSON.stringify({ data }))
} catch (error) {
  process.stdout.write(JSON.stringify({ status: Number(error.status) || 0 }))
}
