import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

export const name = 'annual-report-ppt'
const here = dirname(fileURLToPath(import.meta.url))

/**
 * 该组合包以「Skill + 本地工具」形态工作：
 * - SKILL.md 给 Agent 提供年报→PPT 的工作流与判定规则
 * - tools/fin_extract.py 提供确定性能力（PDF 文本提取/指标定位/回查校验/大纲生成）
 * 工具通过系统 python 调用；所有路径均相对本包解析（换设备可复现，不写死开发机路径）。
 */
export function toolPath() {
  return join(here, 'tools', 'fin_extract.py')
}

export function apply(ctx) {
  if (ctx && typeof ctx.registerTool === 'function') {
    ctx.registerTool({
      name: 'annual_report_extract',
      description: '从年报 PDF 提取财务指标（营收/净利/毛利率/现金流/研发/总资产/EPS），每个指标带页码与原文摘录',
      handler: async ({ pdf, out }) => {
        const { spawnSync } = await import('node:child_process')
        const r = spawnSync('python', [toolPath(), 'extract', pdf, out], { encoding: 'utf8' })
        if (r.status !== 0) throw new Error(r.stderr || 'fin_extract failed')
        return r.stdout
      }
    })
    ctx.registerTool({
      name: 'annual_report_verify',
      description: '校验已提取指标能否在年报 PDF 中逐项回查（found/mismatch/unverifiable）',
      handler: async ({ data, pdf }) => {
        const { spawnSync } = await import('node:child_process')
        const r = spawnSync('python', [toolPath(), 'verify', data, pdf], { encoding: 'utf8' })
        return r.stdout
      }
    })
    ctx.registerTool({
      name: 'annual_report_outline',
      description: '按提取数据生成业绩说明会 PPT 大纲与逐页文字（每页数值带页码出处）',
      handler: async ({ data, out }) => {
        const { spawnSync } = await import('node:child_process')
        const r = spawnSync('python', [toolPath(), 'outline', data, out], { encoding: 'utf8' })
        return r.stdout
      }
    })
  }
  // 无 registerTool 的宿主（以 Skill 形态使用时）：入口为 SKILL.md
}
