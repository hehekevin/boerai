import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

export const name = 'figure-reconcile'
const here = dirname(fileURLToPath(import.meta.url))
export const toolPath = () => join(here, 'tools', 'fig_card.py')

/** 协作形态：编写者与审核者通过「核对卡 + 审核CSV」文件交接，无需同时在线。 */
export function apply(ctx) {
  if (ctx && typeof ctx.registerTool === 'function') {
    const run = async (args) => {
      const { spawnSync } = await import('node:child_process')
      const r = spawnSync('python', [toolPath(), ...args], { encoding: 'utf8' })
      if (r.status !== 0) throw new Error(r.stderr || 'fig_card failed')
      return r.stdout
    }
    ctx.registerTool({ name: 'fig_card_create',
      description: '编写者：为每张图表建立核对卡（数据值/年报页码/excerpt/claims）', handler: (a) => run(['create', a.figures, a.out]) })
    ctx.registerTool({ name: 'fig_card_review',
      description: '审核者：把 reviews.csv 的结论写回核对卡', handler: (a) => run(['review', a.cards, a.reviews]) })
    ctx.registerTool({ name: 'fig_card_merge',
      description: '合并双方记录，输出 agree/disagree/pending 清单', handler: (a) => run(['merge', a.cards, a.reviews, a.out]) })
    ctx.registerTool({ name: 'fig_card_verify',
      description: '自动回查图中数值是否能在年报 PDF 找到（辅助审核）', handler: (a) => run(['verify', a.cards, a.pdf]) })
  }
}
