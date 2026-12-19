import type { ReactNode } from 'react'
import { Alert, Card, Col, Collapse, Row, Space, Tabs, Tag, Typography } from 'antd'
import type { StageRunDetail, StageView, SimilarRequirement } from '../types'
import {
  applicationTypeLabel,
  deliveryTypeLabel,
  formatDuration,
  formatTokens,
  functionTypeLabel,
  reviewAgentLabel,
  shortenCommit,
  statusLabel,
  verdictSeverity,
} from '../utils'
import { EmptyBlock, MarkdownView, SimilarRequirements, StatusTag } from './ui'

type AnyRecord = Record<string, any>

function Section({
  title,
  extra,
  children,
}: {
  title: ReactNode
  extra?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="artifact-section">
      <div className="artifact-section-head">
        <span className="artifact-section-title">{title}</span>
        {extra}
      </div>
      {children}
    </div>
  )
}

function BulletList({ items, empty = '（无）' }: { items: string[]; empty?: string }) {
  if (!items.length) return <span className="muted">{empty}</span>
  return (
    <ul className="clean-list">
      {items.map((item, index) => (
        <li key={`${index}-${item}`}>{item}</li>
      ))}
    </ul>
  )
}

function StringTags({ items, empty = '（无）' }: { items: string[]; empty?: string }) {
  if (!items.length) return <span className="muted">{empty}</span>
  return (
    <Space size={[6, 6]} wrap>
      {items.map((item) => (
        <Tag key={item} color="blue">
          {item}
        </Tag>
      ))}
    </Space>
  )
}

function DiffView({ diff }: { diff: string }) {
  if (!diff || !diff.trim()) return <span className="muted">（无 diff）</span>
  const lines = diff.split('\n')
  const limit = 1500
  const clipped = lines.length > limit
  const shown = clipped ? lines.slice(0, limit) : lines
  return (
    <div>
      <div className="diff-view">
        {shown.map((line, index) => {
          let className = 'diff-line'
          if (
            line.startsWith('+++') ||
            line.startsWith('---') ||
            line.startsWith('diff --git') ||
            line.startsWith('index ') ||
            line.startsWith('new file') ||
            line.startsWith('deleted file')
          ) {
            className += ' meta'
          } else if (line.startsWith('@@')) {
            className += ' hunk'
          } else if (line.startsWith('+')) {
            className += ' add'
          } else if (line.startsWith('-')) {
            className += ' del'
          }
          return (
            <div key={index} className={className}>
              {line || ' '}
            </div>
          )
        })}
      </div>
      {clipped ? <div className="muted">diff 过大，仅显示前 {limit} 行。</div> : null}
    </div>
  )
}

function FindingItem({ finding }: { finding: AnyRecord }) {
  const source = finding.source === 'MODEL' ? '模型建议' : '规则'
  return (
    <Alert
      className="finding-alert"
      type={verdictSeverity(String(finding.severity ?? 'info'))}
      showIcon
      message={
        <Space size={6} wrap>
          <Tag color={finding.source === 'MODEL' ? 'purple' : 'blue'}>{source}</Tag>
          {finding.agent ? (
            <Tag color="geekblue">{reviewAgentLabel(String(finding.agent))}</Tag>
          ) : null}
          <Tag>{String(finding.rule ?? '')}</Tag>
          <span>{String(finding.message ?? '')}</span>
        </Space>
      }
      description={
        finding.file
          ? `${String(finding.file)}${finding.line ? `:${finding.line}` : ''}`
          : undefined
      }
    />
  )
}

function ExtractionView({ contentMd, data }: { contentMd: string; data: AnyRecord }) {
  const affected = (data.affected_projects ?? []) as {
    project_name: string
    reason: string
    confidence?: number
  }[]
  const interfaces = (data.interfaces ?? []) as {
    name: string
    project?: string
    impact?: string
  }[]
  const similar = (data.similar_requirements ?? []) as SimilarRequirement[]
  const businessKnowledge = (data.business_knowledge ?? []) as string[]
  const acceptance = (data.acceptance_criteria ?? []) as string[]
  const openQuestions = (data.open_questions ?? []) as string[]
  const risks = (data.risks ?? []) as string[]

  const scope = (
    <>
      <Section title="受影响工程">
        {affected.length ? (
          <Row gutter={[12, 12]}>
            {affected.map((project) => (
              <Col xs={24} lg={12} key={project.project_name}>
                <div className="mini-card">
                  <div className="mini-card-head">
                    <Typography.Text strong>{project.project_name}</Typography.Text>
                    {project.confidence !== undefined ? (
                      <Tag color="blue">{Math.round(project.confidence * 100)}%</Tag>
                    ) : null}
                  </div>
                  <div className="muted">{project.reason}</div>
                </div>
              </Col>
            ))}
          </Row>
        ) : (
          <span className="muted">（无）</span>
        )}
      </Section>
      <Section title="接口与影响">
        {interfaces.length ? (
          <div className="source-list">
            {interfaces.map((item, index) => (
              <div className="source-row" key={`${item.name}-${index}`}>
                <Typography.Text code>{item.name}</Typography.Text>
                <div className="source-row-meta">
                  {item.project ? <Tag>{item.project}</Tag> : null}
                  <span className="muted">{item.impact}</span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <span className="muted">（无）</span>
        )}
      </Section>
    </>
  )

  return (
    <div className="artifact-body">
      <div className="artifact-summary">
        <Space size={8} wrap>
          <Tag color="blue">{functionTypeLabel(data.function_type)}</Tag>
          <Tag color="purple">{deliveryTypeLabel(data.delivery_type)}</Tag>
        </Space>
        <p>{data.summary}</p>
      </div>
      <Tabs
        items={[
          { key: 'scope', label: '影响面', children: scope },
          {
            key: 'knowledge',
            label: '业务知识',
            children: <BulletList items={businessKnowledge} />,
          },
          {
            key: 'similar',
            label: `相似需求 ${similar.length ? `(${similar.length})` : ''}`,
            children: <SimilarRequirements items={similar} />,
          },
          {
            key: 'acceptance',
            label: '验收与风险',
            children: (
              <>
                <Section title="验收标准">
                  <BulletList items={acceptance} />
                </Section>
                <Section title="待确认问题">
                  <BulletList items={openQuestions} />
                </Section>
                <Section title="风险">
                  <BulletList items={risks} />
                </Section>
              </>
            ),
          },
        ]}
      />
      <Collapse
        className="artifact-collapse"
        items={[
          {
            key: 'md',
            label: '查看 Markdown 报告',
            children: <MarkdownView content={contentMd} />,
          },
        ]}
      />
    </div>
  )
}

function DesignView({
  contentMd,
  data,
  run,
  interactive,
  selectedOption,
  onSelectOption,
}: {
  contentMd: string
  data: AnyRecord
  run: StageRunDetail
  interactive: boolean
  selectedOption: string | null
  onSelectOption: (id: string) => void
}) {
  const options = (run.approval?.options ?? data.options ?? []) as {
    id: string
    title: string
    tradeoffs: string
    recommended: boolean
  }[]
  const projectDesigns = (data.project_designs ?? []) as AnyRecord[]
  const requiredConfig = (data.required_config ?? []) as AnyRecord[]
  const recommended = options.find((option) => option.recommended)

  return (
    <div className="artifact-body">
      <Section
        title={
          <Space size={8}>
            <span>方案选项</span>
            {recommended ? <Tag color="green">推荐 {recommended.id}</Tag> : null}
          </Space>
        }
        extra={<span className="muted">选择一个选项后再确认</span>}
      >
        <Row gutter={[12, 12]}>
          {options.map((option) => {
            const selected = selectedOption === option.id
            return (
              <Col xs={24} md={12} xl={8} key={option.id}>
                <Card
                  size="small"
                  hoverable={interactive}
                  className={`design-option ${selected ? 'selected' : ''} ${interactive ? 'interactive' : ''}`}
                  onClick={() => {
                    if (interactive) onSelectOption(option.id)
                  }}
                  role={interactive ? 'button' : undefined}
                  tabIndex={interactive ? 0 : undefined}
                  onKeyDown={(event) => {
                    if (interactive && (event.key === 'Enter' || event.key === ' ')) {
                      event.preventDefault()
                      onSelectOption(option.id)
                    }
                  }}
                >
                  <div className="option-head">
                    <span className="option-id">
                      <span className={`option-radio ${selected ? 'selected' : ''}`} />
                      {option.id}
                    </span>
                    {option.recommended ? <Tag color="green">推荐</Tag> : null}
                  </div>
                  <div className="option-title">{option.title}</div>
                  <div className="option-tradeoffs">{option.tradeoffs}</div>
                </Card>
              </Col>
            )
          })}
        </Row>
      </Section>

      <Section title="共同方案">
        <MarkdownView content={String(data.common_design ?? '')} />
      </Section>

      <Section title="各工程方案">
        {projectDesigns.length ? (
          <Tabs
            items={projectDesigns.map((project, index) => ({
              key: `${project.project_name ?? 'project'}-${index}`,
              label: String(project.project_name ?? '工程'),
              children: (
                <div>
                  <Space size={8} wrap className="project-design-tags">
                    <Tag color="blue">{applicationTypeLabel(project.change_type)}</Tag>
                    <Typography.Text strong>预期文件</Typography.Text>
                  </Space>
                  <div className="expected-files">
                    {(project.expected_files ?? []).map((file: string) => (
                      <Typography.Text code key={file}>
                        {file}
                      </Typography.Text>
                    ))}
                  </div>
                  <MarkdownView content={String(project.design_md ?? '')} />
                </div>
              ),
            }))}
          />
        ) : (
          <span className="muted">（无）</span>
        )}
      </Section>

      <Section title="待交付配置">
        {requiredConfig.length ? (
          <div className="config-list">
            {requiredConfig.map((item, index) => (
              <div className="config-item" key={`${item.key}-${index}`}>
                <div className="config-item-head">
                  <Typography.Text code>{String(item.key ?? '')}</Typography.Text>
                  <Space size={6} wrap>
                    {item.type ? <Tag>{String(item.type)}</Tag> : null}
                    {item.required !== undefined ? (
                      <Tag color={item.required ? 'gold' : 'default'}>
                        {item.required ? '必填' : '可选'}
                      </Tag>
                    ) : null}
                    {item.owner ? <Tag color="purple">负责：{String(item.owner)}</Tag> : null}
                  </Space>
                </div>
                <div className="muted">{String(item.description ?? '')}</div>
              </div>
            ))}
          </div>
        ) : (
          <span className="muted">（无）</span>
        )}
      </Section>

      <Section title="风险与测试说明">
        <Space direction="vertical" size={8} style={{ width: '100%' }}>
          {(data.risks ?? []).map((item: string, index: number) => (
            <div key={`risk-${index}`} className="notice-line">
              <Tag color="warning">风险</Tag>
              {item}
            </div>
          ))}
          {(data.test_notes ?? []).map((item: string, index: number) => (
            <div key={`test-${index}`} className="notice-line">
              <Tag color="blue">测试</Tag>
              {item}
            </div>
          ))}
          {(data.upstream_alerts ?? []).map((item: string, index: number) => (
            <div key={`alert-${index}`} className="notice-line">
              <Tag color="red">上游提示</Tag>
              {item}
            </div>
          ))}
          {!data.risks?.length && !data.test_notes?.length && !data.upstream_alerts?.length ? (
            <span className="muted">（无）</span>
          ) : null}
        </Space>
      </Section>

      <Collapse
        className="artifact-collapse"
        items={[
          {
            key: 'md',
            label: '查看完整 Markdown 方案',
            children: <MarkdownView content={contentMd} />,
          },
        ]}
      />
    </div>
  )
}

function CodeDevView({ data }: { data: AnyRecord }) {
  const projects = (data.projects ?? []) as AnyRecord[]
  return (
    <div className="artifact-body">
      {data.notes ? <Alert type="info" showIcon message={String(data.notes)} /> : null}
      {projects.map((project) => {
        const tests = (project.tests ?? {}) as AnyRecord
        const autofix = (project.autofix ?? {}) as AnyRecord
        const attempts = (autofix.attempts ?? []) as AnyRecord[]
        const sandboxMode = String(tests.mode ?? '')
        const sandboxDegraded = Boolean(tests.degraded)
        return (
          <div className="code-project" key={String(project.project_name)}>
            <div className="code-project-head">
              <Space size={8} wrap>
                <Typography.Text strong>{String(project.project_name)}</Typography.Text>
                <Tag color="blue">{applicationTypeLabel(project.application_type)}</Tag>
                <Tag color={project.pushed ? 'green' : 'red'}>
                  {project.pushed ? '已自动推送' : '推送失败'}
                </Tag>
                <StatusTag status={String(tests.status ?? 'UNKNOWN')} />
                {sandboxMode === 'docker' ? <Tag color="purple">Docker 沙箱</Tag> : null}
                {sandboxDegraded ? <Tag color="gold">本地回退</Tag> : null}
                {attempts.length ? (
                  <Tag color="volcano">自动修复 ×{attempts.length}</Tag>
                ) : null}
              </Space>
            </div>
            <div className="code-project-meta">
              <span>
                分支：<Typography.Text code>{String(project.branch ?? '')}</Typography.Text>
              </span>
              <span>
                提交：<Typography.Text code>{shortenCommit(project.base_commit)}</Typography.Text> →{' '}
                <Typography.Text code>{shortenCommit(project.head_commit)}</Typography.Text>
              </span>
              <span>
                测试：{String(tests.command ?? '')} · {formatDuration(tests.duration_ms)}
              </span>
            </div>
            <div className="muted">{String(project.summary ?? '')}</div>
            {sandboxDegraded ? (
              <Alert
                className="package-alert"
                type="warning"
                showIcon
                message={String(tests.reason || 'Docker 沙箱不可用，已降级到本地测试')}
              />
            ) : null}
            {!attempts.length &&
            autofix.enabled &&
            autofix.skipped_reason &&
            sandboxMode === 'docker' ? (
              <div className="soft-note">
                自动修复未执行：{String(autofix.skipped_reason)}
              </div>
            ) : null}
            <Section title="改动文件">
              <div className="changed-files">
                {(project.changed_files ?? []).map((file: AnyRecord) => (
                  <Tag key={String(file.path)} color="geekblue">
                    {String(file.status ?? '')} {String(file.path ?? '')}
                  </Tag>
                ))}
                {!project.changed_files?.length ? <span className="muted">（无）</span> : null}
              </div>
            </Section>
            {project.diff ? (
              <Collapse
                className="artifact-collapse"
                items={[
                  {
                    key: 'diff',
                    label: '查看代码 diff',
                    children: <DiffView diff={String(project.diff)} />,
                  },
                ]}
              />
            ) : null}
            {tests.stdout || tests.stderr ? (
              <Collapse
                className="artifact-collapse"
                items={[
                  {
                    key: 'tests',
                    label: `查看测试输出（${String(tests.status ?? '')}）`,
                    children: (
                      <>
                        {tests.stdout ? (
                          <pre className="prompt-box">{String(tests.stdout)}</pre>
                        ) : null}
                        {tests.stderr ? (
                          <pre className="prompt-box error-box">{String(tests.stderr)}</pre>
                        ) : null}
                      </>
                    ),
                  },
                ]}
              />
            ) : null}
            {attempts.length ? (
              <Collapse
                className="artifact-collapse"
                items={[
                  {
                    key: 'autofix',
                    label: `查看自动修复尝试（${attempts.length} 次）`,
                    children: (
                      <div className="autofix-attempts">
                        {attempts.map((attempt, index) => {
                          const tokens = (attempt.tokens ?? {}) as AnyRecord
                          return (
                            <div className="autofix-attempt" key={index}>
                              <Space size={6} wrap>
                                <Typography.Text strong>
                                  第 {String(attempt.attempt)} 次
                                </Typography.Text>
                                <Tag>{String(attempt.failure_class ?? '')}</Tag>
                                <StatusTag status={String(attempt.test_status ?? '')} />
                                <span className="muted">
                                  {formatTokens(tokens.total_tokens)} tokens ·{' '}
                                  {formatDuration(attempt.duration_ms)}
                                </span>
                              </Space>
                              {attempt.summary || attempt.error ? (
                                <div className="soft-note">
                                  {String(attempt.summary || attempt.error)}
                                </div>
                              ) : null}
                            </div>
                          )
                        })}
                      </div>
                    ),
                  },
                ]}
              />
            ) : null}
          </div>
        )
      })}
      {!projects.length ? <EmptyBlock description="没有工程改动记录" /> : null}
    </div>
  )
}

function ReviewAgentCard({
  agent,
  supervisor = false,
}: {
  agent: AnyRecord
  supervisor?: boolean
}) {
  const findings = (agent.findings ?? []) as AnyRecord[]
  const usage = (agent.token_usage ?? {}) as AnyRecord
  return (
    <Card size="small" className={`review-agent-card ${supervisor ? 'supervisor' : ''}`}>
      <div className="review-agent-head">
        <Space size={6} wrap>
          <Typography.Text strong>
            {String(agent.title ?? reviewAgentLabel(String(agent.id ?? '')))}
          </Typography.Text>
          {supervisor ? <Tag color="purple">汇总</Tag> : null}
        </Space>
        <StatusTag status={String(agent.status ?? '')} />
      </div>
      <div className="review-agent-summary">{String(agent.summary || '（无摘要）')}</div>
      <div className="review-agent-meta">
        <Tag color={findings.length ? 'gold' : 'green'}>{findings.length} 条发现</Tag>
        <span className="muted">
          {formatTokens(usage.total_tokens)} tokens · {formatDuration(agent.duration_ms)}
        </span>
      </div>
      {agent.error ? (
        <Alert
          className="review-agent-error"
          type="error"
          showIcon
          message={String(agent.error)}
        />
      ) : null}
      {findings.length ? (
        <Collapse
          ghost
          size="small"
          items={[
            {
              key: 'findings',
              label: `查看本 Agent 的 ${findings.length} 条发现`,
              children: (
                <ul className="clean-list review-agent-findings">
                  {findings.map((finding, index) => (
                    <li key={index}>
                      <Tag
                        color={
                          finding.severity === 'error'
                            ? 'red'
                            : finding.severity === 'warning'
                              ? 'gold'
                              : 'blue'
                        }
                      >
                        {String(finding.severity ?? '')}
                      </Tag>{' '}
                      {String(finding.message ?? '')}
                      {finding.file ? (
                        <span className="muted">（{String(finding.file)}）</span>
                      ) : null}
                    </li>
                  ))}
                </ul>
              ),
            },
          ]}
        />
      ) : null}
    </Card>
  )
}

function CodeReviewView({ contentMd, data }: { contentMd: string; data: AnyRecord }) {
  const checks = (data.checks ?? []) as AnyRecord[]
  const projects = (data.projects ?? []) as AnyRecord[]
  const findings = (data.findings ?? []) as AnyRecord[]
  const projectNames = new Set(projects.map((project) => String(project.project_name)))
  const orphanFindings = findings.filter(
    (finding) => !projectNames.has(String(finding.project_name ?? '')),
  )
  const overall = String(data.overall ?? '')
  const overallType = overall === 'PASS' ? 'success' : overall === 'WARN' ? 'warning' : 'error'
  const parallel = (data.parallel_review ?? null) as AnyRecord | null
  const reviewAgents = (parallel?.agents ?? []) as AnyRecord[]
  const laneAgents = reviewAgents.filter((agent) => agent.id !== 'supervisor')
  const supervisorAgent = reviewAgents.find((agent) => agent.id === 'supervisor')
  return (
    <div className="artifact-body">
      <Alert
        type={overallType}
        showIcon
        message={
          <Space size={8} wrap>
            <StatusTag status={overall} />
            <span>总体结论</span>
          </Space>
        }
        description={String(data.summary ?? '')}
      />
      {parallel ? (
        <Section
          title={
            <Space size={8} wrap>
              <span>LangGraph 并行 Review</span>
              <Tag color="purple">Reviewer · Security · Style → Supervisor</Tag>
            </Space>
          }
          extra={<span className="muted">第 5 阶段内部子图</span>}
        >
          <Row gutter={[12, 12]}>
            {laneAgents.map((agent) => (
              <Col xs={24} md={8} key={String(agent.id)}>
                <ReviewAgentCard agent={agent} />
              </Col>
            ))}
          </Row>
          {supervisorAgent ? (
            <div className="review-supervisor">
              <div className="review-supervisor-arrow">↓ Supervisor 汇总</div>
              <ReviewAgentCard agent={supervisorAgent} supervisor />
            </div>
          ) : null}
        </Section>
      ) : null}
      <Section title="规则检查">
        <div className="check-list">
          {checks.map((check) => (
            <div className="check-row" key={String(check.id)}>
              <StatusTag status={String(check.status ?? '')} />
              <strong>{String(check.id)}</strong>
              <span className="check-title">{String(check.title ?? '')}</span>
              <span className="muted">{String(check.findings ?? 0)} 个问题</span>
            </div>
          ))}
          {!checks.length ? <span className="muted">（无）</span> : null}
        </div>
      </Section>
      <Section title="分工程结果">
        {projects.map((project) => {
          const projectFindings = (project.findings ?? []) as AnyRecord[]
          return (
            <div className="review-project" key={String(project.project_name)}>
              <div className="review-project-head">
                <Space size={8} wrap>
                  <Typography.Text strong>{String(project.project_name)}</Typography.Text>
                  <Tag color="blue">{applicationTypeLabel(project.application_type)}</Tag>
                  {project.in_design === false ? <Tag color="red">方案外</Tag> : null}
                  {project.branch ? (
                    <Typography.Text code>{String(project.branch)}</Typography.Text>
                  ) : null}
                  <StatusTag status={String(project.tests?.status ?? '')} />
                </Space>
              </div>
              {projectFindings.length ? (
                projectFindings.map((finding, index) => (
                  <FindingItem finding={finding} key={`${String(finding.rule)}-${index}`} />
                ))
              ) : (
                <Tag color="green">未发现问题</Tag>
              )}
            </div>
          )
        })}
        {!projects.length ? <span className="muted">（无）</span> : null}
      </Section>
      {orphanFindings.length ? (
        <Section title="总体问题">
          {orphanFindings.map((finding, index) => (
            <FindingItem finding={finding} key={`orphan-${index}`} />
          ))}
        </Section>
      ) : null}
      {data.model_summary && !parallel ? (
        <Section title="模型审查摘要">
          <div className="soft-note">{String(data.model_summary)}</div>
        </Section>
      ) : null}
      {(data.upstream_alerts ?? []).length ? (
        <Alert
          type="warning"
          showIcon
          message="上游提示"
          description={
            <ul className="clean-list">
              {(data.upstream_alerts ?? []).map((item: string, index: number) => (
                <li key={index}>{item}</li>
              ))}
            </ul>
          }
        />
      ) : null}
      <Collapse
        className="artifact-collapse"
        items={[
          {
            key: 'md',
            label: '查看 Markdown 审查报告',
            children: <MarkdownView content={contentMd} />,
          },
        ]}
      />
    </div>
  )
}

function TestPlanView({ contentMd, data }: { contentMd: string; data: AnyRecord }) {
  const cases = (data.cases ?? []) as AnyRecord[]
  return (
    <div className="artifact-body">
      <Space size={8} wrap>
        <Tag color="blue">{cases.length} 个结构化用例</Tag>
        <span className="muted">测试方案，不代表测试已经执行。</span>
      </Space>
      <MarkdownView content={contentMd} />
    </div>
  )
}

function DeploymentView({ data }: { data: AnyRecord }) {
  const projects = (data.projects ?? []) as AnyRecord[]
  return (
    <div className="artifact-body">
      <Alert
        type="info"
        showIcon
        message="当前为模拟测试环境（V1）"
        description="测试命令真实执行；部署地址是模拟地址，不对应真实环境。"
      />
      <Space size={8} wrap>
        <StatusTag status={String(data.overall ?? '')} />
        <span className="muted">总体部署状态</span>
      </Space>
      {projects.map((project) => {
        const tests = (project.tests ?? {}) as AnyRecord
        return (
          <div className="code-project" key={String(project.project_name)}>
            <div className="code-project-head">
              <Space size={8} wrap>
                <Typography.Text strong>{String(project.project_name)}</Typography.Text>
                <StatusTag status={String(project.status ?? '')} />
                <Tag color="gold">模拟</Tag>
              </Space>
            </div>
            <div className="code-project-meta">
              <span>
                分支：<Typography.Text code>{String(project.branch ?? '')}</Typography.Text>
              </span>
              <span>
                测试：<StatusTag status={String(tests.status ?? '')} />{' '}
                {String(tests.command ?? '')}
              </span>
              <span>
                地址：<Typography.Text code copyable>{String(project.url ?? '')}</Typography.Text>
              </span>
            </div>
            {tests.stdout || tests.stderr ? (
              <Collapse
                className="artifact-collapse"
                items={[
                  {
                    key: 'out',
                    label: '查看测试输出',
                    children: (
                      <>
                        {tests.stdout ? <pre className="prompt-box">{String(tests.stdout)}</pre> : null}
                        {tests.stderr ? (
                          <pre className="prompt-box error-box">{String(tests.stderr)}</pre>
                        ) : null}
                      </>
                    ),
                  },
                ]}
              />
            ) : null}
          </div>
        )
      })}
    </div>
  )
}

export function StageArtifact({
  run,
  stage,
  interactive,
  selectedOption,
  onSelectOption,
}: {
  run: StageRunDetail
  stage: StageView
  interactive: boolean
  selectedOption: string | null
  onSelectOption: (optionId: string) => void
}) {
  const artifact =
    run.artifacts.find((item) => item.kind === stage.stage) ?? run.artifacts[0]
  if (!artifact) {
    return (
      <EmptyBlock
        description="本次对话没有产物，可能执行失败。请查看下方错误信息或对话轨迹。"
      />
    )
  }
  const contentMd = artifact.content_md || ''
  const data = (artifact.data ?? {}) as AnyRecord

  switch (stage.stage) {
    case 'REQUIREMENT_DESCRIPTION':
      return <MarkdownView content={contentMd} />
    case 'REQUIREMENT_EXTRACTION':
      return <ExtractionView contentMd={contentMd} data={data} />
    case 'SOLUTION_DESIGN':
      return (
        <DesignView
          contentMd={contentMd}
          data={data}
          run={run}
          interactive={interactive}
          selectedOption={selectedOption}
          onSelectOption={onSelectOption}
        />
      )
    case 'CODE_DEVELOPMENT':
      return <CodeDevView data={data} />
    case 'CODE_REVIEW':
      return <CodeReviewView contentMd={contentMd} data={data} />
    case 'TEST_PLAN':
      return <TestPlanView contentMd={contentMd} data={data} />
    case 'DEPLOYMENT_VERIFICATION':
      return <DeploymentView data={data} />
    default:
      return contentMd ? <MarkdownView content={contentMd} /> : null
  }
}
