import { describe, expect, it } from 'vitest'
import {
  defaultStageFor,
  formatDuration,
  formatSimilarity,
  formatTokens,
  isRuntimeChoiceValid,
  knowledgeKindLabel,
  nextStageFor,
  productReferenceTypeLabel,
  reviewAgentLabel,
  statusLabel,
  tokenSourceLabel,
} from './utils'
import type { ModelProfile, RuntimeProfile, RuntimeSettings, StageView } from './types'

function stage(partial: Partial<StageView>): StageView {
  return {
    stage: 'REQUIREMENT_DESCRIPTION',
    title: '需求描述',
    description: '',
    order: 1,
    owner_space: 'DELIVERY',
    owner_space_name: '交付空间',
    state: 'NOT_STARTED',
    is_current: false,
    latest_run: null,
    runs: [],
    can_run: false,
    can_confirm: false,
    run_block_reason: null,
    ...partial,
  }
}

describe('format helpers', () => {
  it('formats durations for milliseconds, seconds and minutes', () => {
    expect(formatDuration(950)).toBe('950 ms')
    expect(formatDuration(15_320)).toBe('15.3s')
    expect(formatDuration(125_000)).toBe('2m05s')
    expect(formatDuration(null)).toBe('—')
  })

  it('formats token counts and sources', () => {
    expect(formatTokens(1234)).toBe('1,234')
    expect(formatTokens(undefined)).toBe('—')
    expect(tokenSourceLabel('api')).toContain('API')
    expect(tokenSourceLabel('estimated')).toContain('估算')
    expect(tokenSourceLabel('not_applicable')).toContain('不调用模型')
  })

  it('formats similarity and status labels', () => {
    expect(formatSimilarity(0.8)).toBe('80%')
    expect(statusLabel('AWAITING_CONFIRMATION')).toBe('待确认')
    expect(statusLabel('STALE')).toBe('已过期')
    expect(statusLabel('unknown-state')).toBe('unknown-state')
    expect(reviewAgentLabel('logic')).toBe('Reviewer（逻辑）')
    expect(reviewAgentLabel('security')).toBe('Security（安全）')
    expect(reviewAgentLabel('supervisor')).toBe('Supervisor')
    expect(reviewAgentLabel('custom-agent')).toBe('custom-agent')
    expect(productReferenceTypeLabel('APPLICATION')).toBe('应用')
    expect(productReferenceTypeLabel('PROJECT')).toBe('工程')
    expect(productReferenceTypeLabel('EXTENSION_POINT')).toBe('扩展点')
    expect(productReferenceTypeLabel('OTHER')).toBe('OTHER')
  })

  it('maps knowledge kinds', () => {
    expect(knowledgeKindLabel('CODE')).toBe('代码')
    expect(knowledgeKindLabel('MANUAL')).toBe('手工知识')
    expect(knowledgeKindLabel('SOLUTION_DESIGN')).toBe('方案设计')
    expect(knowledgeKindLabel('CUSTOM_KIND')).toBe('CUSTOM_KIND')
  })
})

describe('runtime selection', () => {
  function runtimeProfile(
    key: string,
    available: boolean,
    supportedModels: string[] = [],
  ): RuntimeProfile {
    return {
      key,
      label: key,
      type: key.toUpperCase(),
      description: '',
      available,
      unavailable_reason: available ? '' : 'offline',
      supported_models: supportedModels,
      manages_model: key !== 'native',
      capabilities: {},
    }
  }

  function modelProfile(key: string, available: boolean): ModelProfile {
    return {
      key,
      label: key,
      provider: 'demo',
      model: key,
      base_url: '',
      configured: available,
      available,
      unavailable_reason: available ? '' : 'offline',
      capabilities: {},
    }
  }

  const settings: RuntimeSettings = {
    runtime_key: 'stub',
    model_key: null,
    runtimes: [
      runtimeProfile('stub', true),
      runtimeProfile('native', true, ['deepseek-chat']),
      runtimeProfile('claude-agent', false),
    ],
    models: [modelProfile('deepseek-chat', true), modelProfile('deepseek-reasoner', false)],
  }

  it('accepts model-managed runtimes when available', () => {
    expect(isRuntimeChoiceValid(settings, 'stub', null)).toBe(true)
    expect(isRuntimeChoiceValid(settings, 'stub', 'deepseek-chat')).toBe(true)
    expect(isRuntimeChoiceValid(settings, 'claude-agent', null)).toBe(false)
    expect(isRuntimeChoiceValid(undefined, 'stub', null)).toBe(false)
  })

  it('requires an available model for native', () => {
    expect(isRuntimeChoiceValid(settings, 'native', null)).toBe(false)
    expect(isRuntimeChoiceValid(settings, 'native', 'deepseek-chat')).toBe(true)
    expect(isRuntimeChoiceValid(settings, 'native', 'deepseek-reasoner')).toBe(false)
    expect(isRuntimeChoiceValid(settings, 'native', 'missing-model')).toBe(false)
  })
})

describe('stage helpers', () => {
  const stages = [
    stage({ stage: 'REQUIREMENT_DESCRIPTION', order: 1 }),
    stage({ stage: 'REQUIREMENT_EXTRACTION', order: 2 }),
    stage({ stage: 'SOLUTION_DESIGN', order: 3 }),
  ]

  it('prefers the current stage, then awaiting, then the latest stage with runs', () => {
    expect(defaultStageFor([])).toBeNull()
    expect(
      defaultStageFor([
        stage({ stage: 'A', order: 1 }),
        stage({ stage: 'B', order: 2, is_current: true }),
      ])?.stage,
    ).toBe('B')
    expect(
      defaultStageFor([
        stage({ stage: 'A', order: 1, state: 'AWAITING_CONFIRMATION' }),
        stage({ stage: 'B', order: 2, runs: [{} as never] }),
      ])?.stage,
    ).toBe('A')
    expect(
      defaultStageFor([
        stage({ stage: 'A', order: 1 }),
        stage({ stage: 'B', order: 2, runs: [{} as never] }),
      ])?.stage,
    ).toBe('B')
  })

  it('finds the next stage', () => {
    expect(nextStageFor(stages, 'REQUIREMENT_EXTRACTION')?.stage).toBe('SOLUTION_DESIGN')
    expect(nextStageFor(stages, 'SOLUTION_DESIGN')).toBeNull()
    expect(nextStageFor(stages, 'missing')).toBeNull()
  })
})
