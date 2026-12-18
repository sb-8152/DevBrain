import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

const DEV = { 'X-User': 'dev' }
const DELIVERY = { 'X-User': 'delivery' }

async function apiJson(
  request: APIRequestContext,
  url: string,
  headers: Record<string, string>,
  data?: unknown,
) {
  const response = await request.post(url, { headers, data })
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

test('R&D workspace, reasoning trace, and delivery isolation', async ({ page, request }) => {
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
  await page.locator('.ant-modal-footer button', { hasText: '创建需求' }).click()
  await page.waitForURL(/\/hub\/\d+$/)
  await expect(page.locator('h1.page-title')).toContainText('E2E 预约复诊提醒')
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
