import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

const DEV = { 'X-User': 'dev' }
const DELIVERY = { 'X-User': 'delivery' }

async function apiJson(
  request: APIRequestContext,
  url: string,
  headers: Record<string, string>,
  data?: unknown,
) {
  const response = await request.post(url, { headers, data, timeout: 120_000 })
  if (!response.ok()) {
    throw new Error(`POST ${url} failed: ${response.status()} ${await response.text()}`)
  }
  return response.json()
}

async function switchUser(page: Page, optionText: string, spaceText: string) {
  await page.locator('.user-switcher .ant-select').click()
  await page.locator('.ant-select-item-option', { hasText: optionText }).click()
  await expect(page.locator('.header-left')).toContainText(spaceText)
}

async function openTrace(page: Page) {
  await page.locator('button', { hasText: '对话轨迹' }).first().click()
  const drawer = page.locator('.ant-drawer-content')
  await expect(drawer).toBeVisible()
  return drawer
}

test.describe.configure({ mode: 'serial' })

test('R&D workspace, parallel review, and delivery isolation', async ({ page, request }) => {
  const featuresResponse = await request.get('/api/requirement-hub/features', {
    headers: DEV,
  })
  expect(featuresResponse.ok(), 'feature list should be available').toBeTruthy()
  const features = (await featuresResponse.json()) as Array<{ id: number; code: string }>
  const feature = features.find((item) => item.code === 'RH-1001')
  if (!feature) throw new Error('seeded feature RH-1001 not found')

  const brain = await apiJson(
    request,
    `/api/requirement-hub/features/${feature.id}/brain`,
    DEV,
  )

  const run1 = await apiJson(
    request,
    `/api/instances/${brain.id}/stages/REQUIREMENT_DESCRIPTION/runs`,
    DELIVERY,
    {
      content:
        '预约挂号返回优先标识与优先原因；页面展示优先标识；通过扩展点 registration.priority_rule 由示范医院定制应用实现老年优先，平台工程不改动。',
    },
  )
  await apiJson(request, `/api/stage-runs/${run1.id}/confirm`, DELIVERY, {})

  const run2 = await apiJson(
    request,
    `/api/instances/${brain.id}/stages/REQUIREMENT_EXTRACTION/runs`,
    DELIVERY,
    {},
  )
  await apiJson(request, `/api/stage-runs/${run2.id}/confirm`, DELIVERY, {})

  const run3 = await apiJson(
    request,
    `/api/instances/${brain.id}/stages/SOLUTION_DESIGN/runs`,
    DEV,
    {},
  )

  await page.goto(`/instances/${brain.id}?stage=SOLUTION_DESIGN&runId=${run3.id}`)
  await expect(page.locator('.stage-detail-panel')).toBeVisible()
  await expect(page.locator('.stage-item')).toHaveCount(7)
  await expect(page.locator('.approval-panel')).toBeVisible()

  const drawer = await openTrace(page)
  await expect(drawer).toContainText('系统提示词')
  await expect(drawer).toContainText('思考过程')
  await expect(drawer).toContainText('离线 stub 演示推理')
  await expect(drawer).toContainText('Tokens')
  await page.locator('.ant-drawer-close').click()
  await expect(page.locator('.ant-drawer-content')).toBeHidden()

  const designOptions = (run3.approval?.options ?? []) as Array<{
    id: string
    recommended: boolean
  }>
  const recommended = designOptions.find((option) => option.recommended)?.id
  if (!recommended) throw new Error('design options did not include a recommendation')
  await apiJson(request, `/api/stage-runs/${run3.id}/confirm`, DEV, {
    selected_option: recommended,
  })
  const run4 = await apiJson(
    request,
    `/api/instances/${brain.id}/stages/CODE_DEVELOPMENT/runs`,
    DEV,
    {},
  )
  await apiJson(request, `/api/stage-runs/${run4.id}/confirm`, DEV, {})
  const run5 = await apiJson(
    request,
    `/api/instances/${brain.id}/stages/CODE_REVIEW/runs`,
    DEV,
    {},
  )

  await page.goto(`/instances/${brain.id}?stage=CODE_REVIEW&runId=${run5.id}`)
  await expect(page.locator('.stage-detail-panel')).toBeVisible()
  await expect(page.locator('.approval-panel')).toBeVisible()
  await expect(page.locator('.review-agent-card')).toHaveCount(4)
  await expect(page.locator('.review-supervisor')).toBeVisible()
  const reviewPanel = page.locator('.stage-detail-panel')
  await expect(reviewPanel).toContainText('LangGraph 并行 Review')
  await expect(reviewPanel).toContainText('Reviewer（逻辑）')
  await expect(reviewPanel).toContainText('Security（安全）')
  await expect(reviewPanel).toContainText('Style（规范）')
  await expect(reviewPanel).toContainText('Supervisor')

  const reviewDrawer = await openTrace(page)
  await expect(reviewDrawer).toContainText('Reviewer（逻辑）')
  await expect(reviewDrawer).toContainText('Security（安全）')
  await expect(reviewDrawer).toContainText('Style（规范）')
  await expect(reviewDrawer).toContainText('Supervisor')
  await page.locator('.ant-drawer-close').click()
  await expect(page.locator('.ant-drawer-content')).toBeHidden()

  await switchUser(page, '交付工程师 · 交付空间', '交付空间')
  await page.goto(`/instances/${brain.id}?stage=REQUIREMENT_EXTRACTION&runId=${run2.id}`)
  await expect(page.locator('.stage-detail-panel')).toBeVisible()
  await expect(page.locator('.stage-item')).toHaveCount(2)
  await expect(
    page.locator('.workspace-alert', { hasText: '已移交研发空间' }).first(),
  ).toBeVisible()

  const redactedDrawer = await openTrace(page)
  await expect(redactedDrawer).toContainText('交付空间仅展示阶段产物与确认记录')
  await expect(redactedDrawer).not.toContainText('系统提示词')
  await expect(redactedDrawer).toContainText('阶段产物')
  await page.locator('.ant-drawer-close').click()

  await page.goto('/product-tree')
  await expect(page.getByText('当前空间无权访问')).toBeVisible()
  await expect(page.locator('.app-menu')).not.toContainText('产品树')
})

test('delivery creates a requirement, R&D creates a Brain, delivery runs stage 1', async ({
  page,
}) => {
  await page.goto('/')
  await switchUser(page, '交付工程师 · 交付空间', '交付空间')

  await page.goto('/hub')
  await page.locator('button', { hasText: '新建需求' }).click()
  await expect(page.locator('.ant-modal')).toBeVisible()
  await page.getByLabel('需求标题').fill('E2E 预约复诊提醒')
  await page.getByLabel('需求描述').fill(
    '预约成功后提醒复诊时间，并展示复诊入口；需求应引用注册预约能力。',
  )
  await expect(page.locator('.similar-live-box .similar-item').first()).toBeVisible()
  await page.locator('.ant-modal .ant-select').first().click()
  await page.locator('.ant-select-item-option', { hasText: 'registration-service' }).click()
  await page.keyboard.press('Escape')
  await page.locator('.ant-modal-footer button', { hasText: '创建需求' }).click()
  await page.waitForURL(/\/hub\/\d+$/)
  await expect(page.locator('h1.page-title')).toContainText('E2E 预约复诊提醒')
  await expect(page.locator('.panel-card', { hasText: '产品树引用' }).first()).toContainText(
    'registration-service',
  )
  const featureUrl = page.url()

  await switchUser(page, '研发工程师 · 研发空间', '研发空间')
  await page.goto(featureUrl)
  await page.locator('.page-header button', { hasText: '创建研发大脑' }).click()
  await page.waitForURL(/\/instances\/\d+$/)
  await expect(page.locator('.stage-rail')).toBeVisible()
  const instanceUrl = page.url()

  await switchUser(page, '交付工程师 · 交付空间', '交付空间')
  await page.goto(instanceUrl)
  await expect(page.locator('.stage-detail-panel')).toBeVisible()
  await page.locator('.stage-detail-panel button', { hasText: '运行阶段' }).click()

  const modal = page.locator('.ant-modal')
  await expect(modal).toBeVisible()
  await expect(modal.locator('.ant-modal-title')).toContainText('运行阶段 · 需求描述')
  await modal.locator('textarea').fill(
    '预约成功后提醒复诊时间，并展示复诊入口；在预约页展示复诊配置入口。',
  )
  await modal.locator('.ant-modal-footer button', { hasText: '运行阶段' }).click()

  await expect(page.locator('.approval-panel')).toBeVisible()
  await expect(page.locator('.run-header')).toContainText('待确认')
  await page.locator('.approval-panel button.ant-btn-primary').click()
  await expect(page.locator('.approval-panel')).toHaveCount(0)
  await expect(page.locator('.run-header')).toContainText('已确认')
})

test('BDP relationship view, product-tree maintenance, and knowledge maintenance', async ({
  page,
}) => {
  await page.goto('/')
  await switchUser(page, '研发工程师 · 研发空间', '研发空间')

  await page.goto('/product-tree')
  await expect(page.locator('h1.page-title')).toContainText('产品树与 BDP')
  await page.locator('.ant-segmented-item', { hasText: 'BDP 关系视图' }).click()
  await expect(page.locator('svg[aria-label="BDP 应用依赖关系图"]')).toBeVisible()
  await expect(page.locator('.bdp-canvas')).toContainText('预约挂号')
  await page.locator('.ant-segmented-item', { hasText: '卡片视图' }).click()

  await page.locator('button', { hasText: '维护产品树' }).click()
  const drawer = page.locator('.ant-drawer-content')
  await expect(drawer).toBeVisible()
  await drawer.locator('button', { hasText: '新增应用' }).click()
  let modal = page.locator('.ant-modal')
  await expect(modal).toBeVisible()
  await modal.getByLabel('应用名称').fill('E2E 维护应用')
  await modal.locator('.ant-modal-footer button.ant-btn-primary').click()
  await expect(modal).toBeHidden()
  await expect(drawer).toContainText('E2E 维护应用')

  await drawer.locator('.ant-tabs-tab', { hasText: '工程' }).click()
  await drawer.locator('button', { hasText: '新增工程' }).click()
  modal = page.locator('.ant-modal')
  await expect(modal).toBeVisible()
  await modal.locator('.ant-select').first().click()
  await page
    .locator('.ant-select-item-option', { hasText: 'E2E 维护应用' })
    .last()
    .click()
  await modal.getByLabel('工程名称').fill('e2e-maintenance-project')
  await modal.locator('.ant-modal-footer button.ant-btn-primary').click()
  await expect(modal).toBeHidden()
  await expect(drawer).toContainText('e2e-maintenance-project')
  await page.locator('.ant-drawer-close').click()

  await page.goto('/knowledge')
  await expect(page.locator('h1.page-title')).toContainText('知识库')
  await page.locator('button', { hasText: '新建知识资产' }).click()
  modal = page.locator('.ant-modal')
  await expect(modal).toBeVisible()
  await modal.getByLabel('标题').fill('E2E 维护知识')
  await modal.getByLabel('内容').fill('这是一条由 E2E 创建并维护的业务知识。')
  await modal.locator('.ant-modal-footer button.ant-btn-primary').click()
  await expect(modal).toBeHidden()
  let card = page.locator('.knowledge-card', { hasText: 'E2E 维护知识' }).first()
  await expect(card).toBeVisible()
  await card.locator('button', { hasText: /编\s*辑/ }).click()
  modal = page.locator('.ant-modal')
  await expect(modal).toBeVisible()
  await modal.getByLabel('标题').fill('E2E 维护知识（已编辑）')
  await modal.locator('.ant-modal-footer button.ant-btn-primary').click()
  await expect(modal).toBeHidden()
  card = page.locator('.knowledge-card', { hasText: 'E2E 维护知识（已编辑）' }).first()
  await expect(card).toBeVisible()
  await card.locator('button', { hasText: /删\s*除/ }).click()
  await page.locator('.ant-popconfirm .ant-btn-primary').click()
  await expect(
    page.locator('.knowledge-card', { hasText: 'E2E 维护知识（已编辑）' }),
  ).toHaveCount(0)
})
