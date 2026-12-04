<template>
  <div class="steward-shell">
    <aside class="steward-sidebar">
      <div class="brand-row">
        <div class="brand-lockup">
          <div class="brand-mark" aria-hidden="true">
            <img v-if="agentProfile.avatar_url" :src="agentProfile.avatar_url" alt="" />
            <span v-else>{{ agentProfile.avatar }}</span>
          </div>
          <div>
            <div class="brand-name">L-Port Studio</div>
            <div class="brand-sub">STEWARD / 001</div>
          </div>
        </div>
        <button class="icon-button new-chat" type="button" title="新对话" @click="newChat">
          <Plus :size="17" />
        </button>
      </div>

      <div class="search-box">
        <Search :size="15" />
        <input v-model="sessionSearch" type="search" placeholder="搜索会话" aria-label="搜索会话" />
      </div>

      <div class="session-head">
        <span>会话</span>
        <span class="session-count">{{ filteredSessions.length }}</span>
      </div>

      <div class="session-list">
        <div
          v-for="session in filteredSessions"
          :key="session.id"
          class="session-row"
          :class="{ active: session.id === activeSessionId }"
          role="button"
          tabindex="0"
          @click="selectSession(session.id)"
          @keydown.enter.prevent.self="selectSession(session.id)"
        >
          <span class="session-icon"><MessageSquare :size="15" /></span>
          <span class="session-copy">
            <span class="session-title">{{ session.title || '未命名会话' }}</span>
            <span class="session-time">{{ formatRelative(session.updated_at) }}</span>
          </span>
          <span class="session-actions">
            <button
              type="button"
              class="session-delete"
              :class="{ busy: deletingSessionId === session.id }"
              :disabled="deletingSessionId === session.id"
              :title="`删除会话「${session.title || '未命名会话'}」`"
              @click.stop="removeSession(session)"
            >
              <Loader2 v-if="deletingSessionId === session.id" :size="14" class="spin" />
              <Trash2 v-else :size="14" />
            </button>
            <ChevronRight :size="14" class="session-arrow" />
          </span>
        </div>
        <div v-if="filteredSessions.length === 0" class="session-empty">
          {{ sessions.length === 0 ? '还没有管家会话' : '没有匹配的会话' }}
        </div>
      </div>

      <div class="sidebar-foot">
        <div class="persona-mini">
          <span class="persona-avatar">
            <img v-if="agentProfile.avatar_url" :src="agentProfile.avatar_url" :alt="agentProfile.name" />
            <span v-else>{{ agentProfile.avatar }}</span>
          </span>
          <span class="persona-copy">
            <span class="persona-latin">{{ agentProfile.latin_name }} / STEWARD 001</span>
            <span class="persona-name">{{ agentProfile.name }} <em>值班中</em></span>
            <span class="persona-role">{{ agentProfile.role }}</span>
          </span>
        </div>
        <div class="instance-card">
          <div class="instance-head">
            <span class="live-dot" :class="statusTone" />
            <span>当前实例</span>
            <span class="instance-code">{{ status?.nodes?.[0]?.name || '未连接' }}</span>
          </div>
          <div class="instance-row">
            <span>队列</span>
            <span class="mono">{{ status?.queue?.queued ?? '—' }} / {{ status?.queue?.running ?? '—' }}</span>
          </div>
          <div class="instance-row">
            <span>模型目录</span>
            <span class="mono instance-path" :title="status?.model_root?.path || ''">
              {{ status?.model_root?.ok ? '已挂载' : '未挂载' }}
            </span>
          </div>
        </div>
        <div class="side-links">
          <button type="button" class="side-link memory-link" @click="openMemory()">
            <Brain :size="15" />长期记忆
          </button>
          <router-link to="/assets" class="side-link"><HardDrive :size="15" />资源管理</router-link>
          <router-link to="/queue" class="side-link"><ListChecks :size="15" />运行队列</router-link>
        </div>
      </div>
    </aside>

    <main class="steward-main">
      <header class="steward-header">
        <div class="header-title">
          <div class="header-kicker">{{ agentProfile.latin_name.toUpperCase() }} / RESOURCE KEEPER</div>
          <h1>{{ activeSessionTitle }}</h1>
        </div>
        <div class="header-actions">
          <span class="health-pill" :class="statusTone">
            <span class="live-dot" :class="statusTone" />
            {{ statusLabel }}
          </span>
          <button
            class="header-link permission-entry"
            :class="{ direct: permissionMode === 'direct' }"
            type="button"
            :title="permissionMode === 'direct' ? '完全模式：写操作直接执行' : '审批模式：写操作需要批准'"
            @click="permissionOpen = true"
          >
            <Zap v-if="permissionMode === 'direct'" :size="15" />
            <ShieldCheck v-else :size="15" />
            {{ permissionMode === 'direct' ? '完全模式' : '审批模式' }}
          </button>
          <button class="header-link loadout-entry" type="button" @click="openLoadout('skills')">
            <Blocks :size="15" />技能与插件
          </button>
          <router-link to="/assets" class="header-link"><HardDrive :size="15" />资源管理</router-link>
          <router-link to="/queue" class="header-link"><ListChecks :size="15" />队列</router-link>
        </div>
      </header>

      <div v-if="activity.running && !loading" class="background-banner running">
        <Loader2 :size="15" class="spin" />
        <strong>后台会话仍在执行</strong>
        <span class="background-hint">{{ activity.hint || '正在读取资源状态' }}</span>
        <span class="background-meta">{{ activity.toolCount }} 个工具</span>
        <button
          v-if="activity.sessionId && activity.sessionId !== activeSessionId"
          type="button"
          class="background-action"
          @click="selectSession(activity.sessionId)"
        >
          查看会话
        </button>
        <button type="button" class="background-action danger" @click="stop">
          <Square :size="12" />
          停止
        </button>
      </div>
      <div
        v-else-if="activity.status === 'error' && !loading && activity.sessionId && activity.sessionId !== activeSessionId"
        class="background-banner error"
      >
        <AlertTriangle :size="15" />
        <strong>后台会话执行失败</strong>
        <span class="background-hint">{{ activity.error || '没有拿到错误详情' }}</span>
        <button type="button" class="background-action" @click="selectSession(activity.sessionId)">查看会话</button>
        <button type="button" class="background-action" @click="activity.dismiss()">收起</button>
      </div>

      <section ref="chatStage" class="chat-stage" aria-live="polite" @scroll.passive="onChatScroll">
        <div v-if="messages.length === 0 && !historyLoading" class="empty-state">
          <div class="empty-stage">
            <div class="empty-copy">
              <div class="empty-orb" aria-hidden="true">
                <div class="orb-ring ring-a" />
                <div class="orb-ring ring-b" />
                <div class="orb-core">
                  <img v-if="agentProfile.avatar_url" :src="agentProfile.avatar_url" alt="" />
                  <span v-else>{{ agentProfile.avatar }}</span>
                </div>
              </div>
              <div class="empty-kicker">{{ agentProfile.name }} / {{ agentProfile.latin_name.toUpperCase() }} · STEWARD 001</div>
              <h2>今天想让我检查什么？</h2>
              <p class="empty-lede">
                我会先读取 L-Port 的真实状态，再给结论。下载模型、注册工作流、修改节点配置都会先生成审批卡，确认后才执行。
              </p>
              <div class="quick-grid">
                <button
                  v-for="action in quickActions"
                  :key="action.key"
                  type="button"
                  class="quick-card"
                  :disabled="loading"
                  @click="send(action.prompt)"
                >
                  <component :is="action.icon" :size="18" class="quick-icon" />
                  <span class="quick-copy">
                    <span class="quick-label">{{ action.label }}</span>
                    <span class="quick-hint">{{ action.hint }}</span>
                  </span>
                  <ArrowUp :size="15" class="quick-arrow" />
                </button>
              </div>
              <div class="capability-strip">
                <span><Activity :size="14" />环境体检</span>
                <span><Boxes :size="14" />模型盘点</span>
                <span><GitBranch :size="14" />工作流诊断</span>
                <span><ShieldCheck :size="14" />审批式写操作</span>
              </div>
            </div>

            <aside v-if="agentProfile.figure_url" class="operator-bay">
              <div class="operator-figure">
                <img :src="agentProfile.figure_url" :alt="agentProfile.name + ' 角色立绘'" />
              </div>
              <div class="operator-plate">
                <span class="operator-index">STEWARD / 001 · OPERATOR</span>
                <strong>{{ agentProfile.name }}</strong>
                <span class="operator-role">{{ agentProfile.role }}</span>
                <span class="operator-quote">“{{ agentProfile.quote }}”</span>
              </div>
            </aside>
          </div>
        </div>

        <div v-if="historyLoading" class="history-loading">
          <Loader2 :size="18" class="spin" /> 正在读取会话记录
        </div>

        <div v-else-if="messages.length > 0" class="message-list">
          <article
            v-for="(message, messageIndex) in messages"
            :key="message.id"
            :data-message-index="messageIndex"
            class="message"
            :class="message.role"
          >
            <div v-if="message.role === 'assistant'" class="message-head">
              <span class="assistant-avatar">
                <img v-if="agentProfile.avatar_url" :src="agentProfile.avatar_url" :alt="agentProfile.name" />
                <span v-else>{{ agentProfile.avatar }}</span>
              </span>
              <span class="assistant-name">{{ agentProfile.latin_name.toUpperCase() }}</span>
              <span class="message-time">{{ formatClock(message.createdAt) }}</span>
            </div>

            <div v-if="message.role === 'user'" class="user-bubble">
              <span>{{ message.content }}</span>
              <div v-if="message.attachments?.length" class="user-attachments">
                <span v-for="attachment in message.attachments" :key="attachment.id" class="user-attachment">
                  <ImageIcon v-if="attachment.kind === 'image'" :size="11" />
                  <FileText v-else :size="11" />
                  {{ attachment.filename }}
                </span>
              </div>
            </div>

            <div v-else class="assistant-body">
              <div v-if="message.trace?.length" class="tool-trace">
                <details>
                  <summary>
                    <Activity :size="14" />
                    <span>思考与工具</span>
                    <span class="trace-count">{{ message.trace.length }}</span>
                    <span class="trace-toggle">展开</span>
                    <ChevronDown :size="13" class="trace-chevron" />
                  </summary>
                  <div class="trace-list">
                    <div v-for="step in message.trace" :key="step.id" class="trace-row">
                      <span class="trace-state" :class="step.status">
                        <Loader2 v-if="step.status === 'running'" :size="13" class="spin" />
                        <CheckCircle2 v-else-if="step.status === 'done'" :size="13" />
                        <XCircle v-else :size="13" />
                      </span>
                      <span class="trace-label">{{ step.label }}</span>
                      <span v-if="step.argSummary" class="trace-arg">{{ step.argSummary }}</span>
                      <span v-if="step.error" class="trace-error">{{ step.error }}</span>
                      <span v-else-if="step.preview" class="trace-preview">{{ step.preview }}</span>
                    </div>
                  </div>
                </details>
              </div>

              <div
                v-if="message.content"
                class="assistant-markdown"
                v-html="renderMarkdown(message.content)"
                @click="onMarkdownClick"
              />

              <div v-if="message.streaming && !message.content" class="thinking-row">
                <span class="thinking-dots"><i /><i /><i /></span>
                <span>{{ message.hint || '正在读取资源状态' }}</span>
              </div>

              <div v-if="message.artifacts?.length" class="artifact-grid">
                <article v-for="artifact in message.artifacts" :key="artifact.title + artifact.kind" class="artifact-card">
                  <header class="artifact-head">
                    <span class="artifact-icon"><component :is="artifactIcon(artifact.kind)" :size="16" /></span>
                    <div>
                      <div class="artifact-kicker">{{ artifactKindLabel(artifact.kind) }}</div>
                      <h3>{{ artifact.title }}</h3>
                    </div>
                    <span class="artifact-summary">{{ artifact.summary }}</span>
                  </header>

                  <div v-if="artifact.kind === 'environment'" class="artifact-body">
                    <div v-for="check in artifactChecks(artifact)" :key="check.name" class="check-row">
                      <span class="check-dot" :class="check.status" />
                      <span class="check-name">{{ check.name }}</span>
                      <span class="check-detail">{{ check.detail }}</span>
                    </div>
                  </div>

                  <div v-else-if="artifact.kind === 'models'" class="artifact-body">
                    <div class="metric-row">
                      <div><strong>{{ artifactNumber(artifact, 'total_models') }}</strong><span>模型</span></div>
                      <div><strong>{{ artifactNumber(artifact, 'category_count') }}</strong><span>分类</span></div>
                      <div><strong>{{ artifactArrayLength(artifact, 'nodes') }}</strong><span>节点</span></div>
                    </div>
                    <div class="chip-cloud">
                      <span v-for="cat in artifactCategories(artifact)" :key="cat.name" class="data-chip">
                        {{ cat.name }} <b>{{ cat.count }}</b>
                      </span>
                    </div>
                  </div>

                  <div v-else-if="artifact.kind === 'model_search'" class="artifact-body">
                    <div v-for="item in artifactSearchResults(artifact)" :key="item.id" class="search-result">
                      <a :href="item.url" target="_blank" rel="noreferrer">{{ item.id }}</a>
                      <span class="mono">↓ {{ item.downloads ?? 0 }}</span>
                    </div>
                    <p v-if="!artifactSearchResults(artifact).length" class="muted">没有检索到候选。</p>
                  </div>

                  <div v-else-if="artifact.kind === 'workflow' || artifact.kind === 'workflow_list'" class="artifact-body">
                    <template v-if="artifact.kind === 'workflow'">
                      <div class="metric-row">
                        <div><strong>{{ artifactNumber(artifact, 'node_count') }}</strong><span>节点</span></div>
                        <div><strong>{{ artifactNumber(artifact, 'param_count') }}</strong><span>参数</span></div>
                        <div><strong>{{ artifactBool(artifact, 'requires_image') ? '是' : '否' }}</strong><span>需图片</span></div>
                      </div>
                      <div v-if="artifactStringList(artifact, 'missing_nodes').length" class="warning-block">
                        <span class="warning-label">缺失节点</span>
                        <span>{{ artifactStringList(artifact, 'missing_nodes').join(' · ') }}</span>
                      </div>
                      <div v-if="artifactStringList(artifact, 'missing_models').length" class="warning-block amber">
                        <span class="warning-label">缺失模型</span>
                        <span>{{ artifactStringList(artifact, 'missing_models').join(' · ') }}</span>
                      </div>
                      <p v-if="artifactStringList(artifact, 'warnings').length" class="muted">{{ artifactStringList(artifact, 'warnings').join(' / ') }}</p>
                    </template>
                    <template v-else>
                      <div v-for="item in artifactWorkflows(artifact)" :key="item.id" class="search-result">
                        <span>{{ item.name }}</span>
                        <span class="mono">{{ item.task_type }} · {{ item.param_count }} 参数</span>
                      </div>
                    </template>
                  </div>

                  <div v-else-if="artifact.kind === 'queue'" class="artifact-body">
                    <div class="metric-row">
                      <div><strong>{{ artifactNumber(artifact, 'queued') }}</strong><span>排队</span></div>
                      <div><strong>{{ artifactNumber(artifact, 'running') }}</strong><span>执行中</span></div>
                      <div><strong>{{ artifactNumber(artifact, 'failed_total') }}</strong><span>累计失败</span></div>
                    </div>
                  </div>

                  <div v-else-if="artifact.kind === 'logs'" class="artifact-body logs-body">
                    <pre>{{ artifactLogLines(artifact) }}</pre>
                  </div>

                  <div v-else-if="artifact.kind === 'plugins'" class="artifact-body">
                    <div class="metric-row">
                      <div><strong>{{ artifactArrayLength(artifact, 'plugins') }}</strong><span>插件</span></div>
                      <div><strong>{{ artifactArrayLength(artifact, 'skills') }}</strong><span>技能</span></div>
                      <div><strong>{{ artifactString(artifact, 'runtime_version') || '—' }}</strong><span>运行时</span></div>
                    </div>
                    <div class="chip-cloud">
                      <span v-for="skill in artifactSkillNames(artifact)" :key="skill" class="data-chip">{{ skill }}</span>
                    </div>
                  </div>

                  <footer class="artifact-foot">
                    <span>{{ artifactKindLabel(artifact.kind) }}</span>
                    <span>{{ artifact.kind === 'environment' ? '只读体检' : '来自 L-Port' }}</span>
                  </footer>
                </article>
              </div>

              <div v-if="message.error" class="message-error">
                <AlertTriangle :size="15" />
                <span>{{ message.error }}</span>
              </div>
            </div>
          </article>
        </div>

        <section v-if="approvals.length" class="approval-section">
          <div class="section-head">
            <ShieldCheck :size="16" />
            <span>{{ pendingApprovalCount ? '待审批' : '审批记录' }}</span>
            <span v-if="pendingApprovalCount" class="section-badge">{{ pendingApprovalCount }}</span>
            <button v-if="finishedApprovalCount" type="button" class="approval-clear" @click="clearFinishedApprovals">
              <X :size="12" />
              清除已结束
            </button>
          </div>
          <article
            v-for="approval in approvals"
            :key="approval.token"
            class="approval-card"
            :class="approval.status"
          >
            <header class="approval-head">
              <span class="approval-icon"><ShieldCheck :size="17" /></span>
              <div>
                <div class="approval-kicker">{{ toolLabel(approval.tool) }} · WRITE APPROVAL</div>
                <h3>{{ approval.summary }}</h3>
              </div>
              <span class="approval-status">{{ approvalStatusLabel(approval.status) }}</span>
            </header>
            <div class="approval-details">
              <div v-for="[key, value] in approvalDetailRows(approval)" :key="key" class="approval-detail">
                <span>{{ approvalDetailLabel(key) }}</span>
                <strong>{{ formatDetailValue(value) }}</strong>
              </div>
            </div>
            <div v-if="approval.tool === 'model_delete_request' && approvalDeleteFiles(approval).length" class="approval-file-list">
              <div v-for="path in approvalDeleteFiles(approval)" :key="path" class="approval-file-row">{{ path }}</div>
            </div>
            <div v-if="approval.status === 'pending'" class="approval-actions">
              <button type="button" class="btn ghost" :disabled="isDeciding(approval.token)" @click="decide(approval, 'reject')">
                拒绝
              </button>
              <button type="button" class="btn approve" :disabled="isDeciding(approval.token)" @click="decide(approval, 'approve')">
                <Loader2 v-if="isDeciding(approval.token)" :size="14" class="spin" />
                <CheckCircle2 v-else :size="15" />
                {{ approvalActionLabel(approval) }}
              </button>
            </div>
            <div v-else-if="approval.status === 'failed'" class="approval-error">
              <AlertTriangle :size="14" />{{ approval.error || '执行失败' }}
            </div>
            <div v-else class="approval-result">
              <span>审批{{ approval.status === 'executed' ? '已执行' : approvalStatusLabel(approval.status) }}</span>
              <span v-if="approval.result && approval.result.name">· {{ approval.result.name }}</span>
            </div>
          </article>
        </section>

        <section v-if="visibleJobs.length" class="job-section">
          <div class="section-head">
            <Download :size="16" />
            <span>下载任务</span>
            <span class="section-badge">{{ visibleJobs.length }}</span>
          </div>
          <article v-for="job in visibleJobs" :key="job.id" class="job-card">
            <div class="job-top">
              <span class="job-name">{{ jobFileName(job) }}</span>
              <span class="job-status" :class="job.status">{{ jobStatusLabel(job.status) }}</span>
            </div>
            <div class="job-progress"><span :style="{ width: `${jobPercent(job)}%` }" /></div>
            <div class="job-meta">
              <span>{{ jobProgressText(job) }}</span>
              <span v-if="job.result?.path" class="mono">{{ job.result.path }}</span>
              <span v-if="job.error" class="job-error">{{ job.error }}</span>
            </div>
          </article>
        </section>

        <div ref="chatBottom" class="chat-bottom-spacer" />
      </section>

      <footer class="composer-area">
        <div v-if="pageError" class="composer-error"><AlertTriangle :size="14" />{{ pageError }}</div>
        <div v-if="queuedMessages.length" class="composer-queue">
          <div class="composer-queue-head">
            <span class="queue-pulse" :class="{ interrupting: !!interruptingQueueId }" />
            <strong>{{ queuedMessages.length }} 条待发送</strong>
            <span v-if="interruptingQueueId">正在打断当前轮…</span>
            <span v-else-if="queuePaused">当前轮已中断，确认后继续发送</span>
            <span v-else>本轮结束后自动发送</span>
            <button
              v-if="queuePaused && !interruptingQueueId"
              type="button"
              class="queue-send"
              :disabled="!queueResumeReady"
              @mousedown.prevent
              @click="resumeQueuedMessages"
            >{{ queueResumeReady ? '发送排队' : '等待中断…' }}</button>
            <button
              type="button"
              class="queue-clear"
              :disabled="!!interruptingQueueId"
              @mousedown.prevent
              @click="clearQueuedMessages"
            >清空</button>
          </div>
          <div class="composer-queue-list">
            <div
              v-for="item in queuedMessages"
              :key="item.id"
              class="queue-item"
              :class="{ editing: editingQueueId === item.id, sending: item.sending }"
            >
              <CornerDownRight :size="12" />
              <template v-if="editingQueueId === item.id">
                <input
                  :ref="bindQueueEditInput"
                  v-model="queueEditText"
                  class="queue-edit-input"
                  maxlength="12000"
                  aria-label="编辑待发送消息"
                  @keydown.enter.prevent="commitQueueEdit(item)"
                  @keydown.esc.prevent="cancelQueueEditAndResume"
                  @blur="commitQueueEdit(item)"
                />
                <span class="queue-item-actions">
                  <button type="button" class="queue-action" title="保存" @mousedown.prevent @click="commitQueueEdit(item)">
                    <Check :size="13" />
                  </button>
                  <button type="button" class="queue-action" title="取消编辑" @mousedown.prevent @click="cancelQueueEditAndResume">
                    <X :size="13" />
                  </button>
                </span>
              </template>
              <template v-else>
                <span class="queue-item-text" :title="item.text" @dblclick="beginQueueEdit(item)">{{ item.text }}</span>
                <em v-if="item.attachments.length">+{{ item.attachments.length }} 附件</em>
                <span class="queue-item-actions">
                  <button
                    type="button"
                    class="queue-action"
                    title="编辑这条消息"
                    :disabled="!!interruptingQueueId"
                    @mousedown.prevent
                    @click="beginQueueEdit(item)"
                  >
                    <Pencil :size="13" />
                  </button>
                  <button
                    type="button"
                    class="queue-action danger"
                    title="删除这条消息"
                    :disabled="!!interruptingQueueId"
                    @mousedown.prevent
                    @click="removeQueuedMessage(item.id)"
                  >
                    <Trash2 :size="13" />
                  </button>
                  <button
                    type="button"
                    class="queue-action send-now"
                    :title="loading || activity.running ? '立即发送并打断当前轮' : '立即发送'"
                    :disabled="!!interruptingQueueId || uploadingAttachments > 0"
                    @mousedown.prevent
                    @click="sendQueuedNow(item)"
                  >
                    <Loader2 v-if="item.sending" :size="13" class="spin" />
                    <Send v-else :size="13" />
                  </button>
                </span>
              </template>
            </div>
          </div>
        </div>
        <div v-if="pendingAttachments.length || uploadingAttachments > 0" class="composer-pending">
          <article
            v-for="attachment in pendingAttachments"
            :key="attachment.id"
            class="composer-pending-file"
            :title="attachment.filename"
          >
            <img
              v-if="attachment.kind === 'image' && attachment.url"
              :src="attachment.url"
              class="pending-thumb pending-thumb-action"
              alt=""
              :title="`点击插入 ${pendingAttachmentLabel(attachment)}`"
              @click.stop="insertPendingImage(attachment)"
            />
            <span
              v-else
              class="pending-file-icon"
              :class="attachment.kind"
              :title="attachment.kind === 'image' ? `点击插入 ${pendingAttachmentLabel(attachment)}` : attachment.filename"
              @click.stop="insertPendingImage(attachment)"
            >
              <ImageIcon v-if="attachment.kind === 'image'" :size="15" />
              <FileText v-else :size="15" />
            </span>
            <span class="pending-copy">
              <span class="pending-name">{{ attachment.filename }}</span>
              <span class="pending-kind">{{ pendingAttachmentLabel(attachment) }}</span>
            </span>
            <button
              type="button"
              class="pending-remove"
              title="移除附件"
              :disabled="loading"
              @click="removePendingAttachment(attachment)"
            >
              <X :size="13" />
            </button>
          </article>
          <span v-if="uploadingAttachments > 0" class="pending-uploading">
            <Loader2 :size="13" class="spin" />正在上传 {{ uploadingAttachments }} 个附件
          </span>
        </div>
        <div class="composer-box">
          <AgentComposerInput
            ref="composerInput"
            v-model="inputText"
            :images="pendingAttachments"
            :disabled="uploadingAttachments > 0"
            placeholder="告诉青汐你要推进什么，或者只是聊聊。也可以让她巡检环境、查队列。"
            @send="send"
          />
          <div class="composer-bar">
            <div class="composer-tools">
              <button
                type="button"
                class="composer-upload"
                title="上传图片或文档（单个不超过 20MB）"
                aria-label="上传附件"
                :disabled="loading || uploadingAttachments > 0"
                @click="pickAttachment"
              >
                <Loader2 v-if="uploadingAttachments > 0" :size="14" class="spin" />
                <Paperclip v-else :size="14" />
              </button>
              <span class="composer-divider" aria-hidden="true" />
              <button type="button" class="composer-tool" title="管理技能" @click="openLoadout('skills')">
                <Sparkles :size="13" />
                <span>技能</span>
                <em v-if="loadoutInventory">{{ loadoutSkills.filter((item) => item.enabled).length }}/{{ loadoutSkills.length }}</em>
              </button>
              <button type="button" class="composer-tool" title="管理 DSH 插件" @click="openLoadout('plugins')">
                <Blocks :size="13" />
                <span>插件</span>
                <em v-if="loadoutInventory">{{ loadoutPlugins.filter((item) => item.enabled).length }}/{{ loadoutPlugins.length }}</em>
              </button>
              <input
                ref="attachmentInput"
                type="file"
                hidden
                multiple
                :accept="ATTACHMENT_ACCEPT"
                @change="onAttachmentPicked"
              />
            </div>
            <div class="composer-actions">
              <span class="composer-hint">{{ loading ? 'Enter 排队 · Shift+Enter 换行' : 'Enter 发送 · Shift+Enter 换行' }}</span>
              <button v-if="loading" type="button" class="stop-button" title="停止生成" @click="stop">
                <Square :size="12" />停止
              </button>
              <button
                type="button"
                class="send-button"
                :class="{ queue: loading }"
                :disabled="(!inputText.trim() && !pendingAttachments.length) || uploadingAttachments > 0"
                :title="loading ? '本轮结束后自动发送' : '发送'"
                @click="send()"
              >
                <span>{{ loading ? '排队' : '发送' }}</span>
                <ArrowUp :size="15" />
              </button>
            </div>
          </div>
        </div>
        <div class="composer-foot">
          <span class="composer-note">{{ permissionMode === 'direct' ? '完全模式：写操作直接执行并审计；删除/下载/服务控制立即生效。' : '审批模式：写操作生成审批卡，批准后执行。' }}</span>
          <span class="composer-signature">STEWARD / COMPOSER</span>
        </div>
      </footer>
    </main>

    <Teleport to=".composer-box">
      <Transition name="loadout-pop">
        <aside
          v-if="loadoutOpen"
          class="loadout-float"
          role="dialog"
          aria-label="技能与插件"
          aria-labelledby="loadout-title"
          tabindex="-1"
          @pointerdown.stop
        >
        <header class="loadout-head">
          <div>
            <div class="loadout-kicker">STEWARD / LOADOUT BAY</div>
            <h2 id="loadout-title">技能与插件</h2>
            <p>{{ permissionMode === 'direct' ? '技能是她的操作规程，插件是 DSH 的能力模块；完全模式下变更直接执行并审计。' : '技能是她的操作规程，插件是 DSH 的能力模块。所有变更批准后生效。' }}</p>
          </div>
          <button class="loadout-close" type="button" title="关闭" @click="closeLoadout">
            <X :size="17" />
          </button>
        </header>

        <div class="loadout-tabs" role="tablist" aria-label="技能与插件">
          <button
            type="button"
            role="tab"
            :aria-selected="loadoutTab === 'skills'"
            :class="{ active: loadoutTab === 'skills' }"
            @click="loadoutTab = 'skills'"
          >
            本地技能
            <span>{{ loadoutSkills.filter((item) => item.enabled).length }}/{{ loadoutSkills.length }}</span>
          </button>
          <button
            type="button"
            role="tab"
            :aria-selected="loadoutTab === 'plugins'"
            :class="{ active: loadoutTab === 'plugins' }"
            @click="loadoutTab = 'plugins'"
          >
            DSH 插件
            <span>{{ loadoutPlugins.filter((item) => item.enabled).length }}/{{ loadoutPlugins.length }}</span>
          </button>
        </div>

        <div class="loadout-scroll">
          <div v-if="loadoutLoading" class="loadout-loading">
            <Loader2 :size="16" class="spin" /> 正在读取 profile 舱单
          </div>
          <div v-else-if="loadoutError" class="loadout-error">
            <AlertTriangle :size="15" />
            <span>{{ loadoutError }}</span>
            <button type="button" @click="loadLoadoutInventory"><RefreshCw :size="13" />重试</button>
          </div>

          <template v-else-if="loadoutTab === 'skills'">
            <div class="loadout-section-head">
              <Sparkles :size="15" />
              <span>技能舱</span>
              <em>{{ loadoutInventory?.profile || '' }}</em>
            </div>
            <form class="loadout-install" @submit.prevent="uploadSkillPackage">
              <div class="loadout-install-head">
                <Upload :size="15" />
                <span>上传技能包</span>
                <em>.zip · 必须含 SKILL.md</em>
              </div>
              <div class="loadout-file-row">
                <label class="loadout-file-pick" :class="{ disabled: !!loadoutRequesting }">
                  <Upload :size="13" />
                  选择 ZIP
                  <input
                    ref="skillFileInput"
                    type="file"
                    accept=".zip,application/zip"
                    :disabled="!!loadoutRequesting"
                    @change="onSkillFileChange"
                  />
                </label>
                <span class="loadout-file-name">{{ skillFile?.name || '尚未选择技能包' }}</span>
                <button type="submit" :disabled="!skillFile || !!loadoutRequesting">
                  <Loader2 v-if="loadoutRequesting === 'skill-upload'" :size="14" class="spin" />
                  <Plus v-else :size="14" />
                  {{ permissionMode === 'direct' ? '直接安装' : '创建审批' }}
                </button>
              </div>
              <p>{{ permissionMode === 'direct' ? '完全模式下直接解包到 profile；核心技能名不可覆盖，非法路径和符号链接会被拒绝。' : '批准后才会解包到 profile；核心技能名不可覆盖，非法路径和符号链接会被拒绝。' }}</p>
            </form>
            <article v-for="skill in loadoutSkills" :key="skill.name" class="loadout-row" :class="{ off: !skill.enabled }">
              <span class="loadout-icon skill"><Sparkles :size="16" /></span>
              <div class="loadout-copy">
                <div class="loadout-name">
                  {{ skill.name }}
                  <span v-if="skill.core" class="loadout-core">核心</span>
                  <span v-if="skillPending(skill.name)" class="loadout-pending">待审批</span>
                </div>
                <p>{{ skill.description || '这个技能还没有填写说明。' }}</p>
              </div>
              <span class="loadout-state" :class="{ on: skill.enabled }">{{ skill.enabled ? '启用中' : '已停用' }}</span>
              <button
                v-if="!skill.core"
                type="button"
                class="loadout-switch"
                :class="{ on: skill.enabled }"
                :disabled="!!skillPending(skill.name) || !!loadoutRequesting"
                :aria-label="skill.enabled ? `停用 ${skill.name}` : `启用 ${skill.name}`"
                @click="toggleSkill(skill)"
              >
                <span />
              </button>
              <span v-else class="loadout-lock" title="核心技能不可停用"><ShieldCheck :size="14" />常驻</span>
              <button
                v-if="!skill.core"
                type="button"
                class="loadout-remove"
                :disabled="!!skillPending(skill.name) || !!loadoutRequesting"
                :title="`删除 ${skill.name}`"
                @click="removeSkill(skill)"
              >
                <Trash2 :size="14" />
              </button>
            </article>
            <p v-if="!loadoutSkills.length" class="loadout-empty">profile 里还没有本地技能。</p>
          </template>

          <template v-else>
            <div class="loadout-section-head">
              <Blocks :size="15" />
              <span>插件舱</span>
              <em>运行时 {{ loadoutInventory?.runtime_version || '未识别' }}</em>
            </div>
            <article v-for="plugin in loadoutPlugins" :key="plugin.name" class="loadout-row" :class="{ off: !plugin.enabled }">
              <span class="loadout-icon plugin"><Blocks :size="16" /></span>
              <div class="loadout-copy">
                <div class="loadout-name">
                  {{ pluginShortName(plugin.name) }}
                  <span class="loadout-version">v{{ plugin.version || '—' }}</span>
                  <span v-if="plugin.core" class="loadout-core">核心</span>
                  <span v-if="pluginPending(plugin.name)" class="loadout-pending">待审批</span>
                </div>
                <p>{{ pluginDescription(plugin) }}</p>
              </div>
              <span class="loadout-state" :class="{ on: plugin.enabled }">{{ plugin.enabled ? '已启用' : '未启用' }}</span>
              <button
                v-if="!plugin.core"
                type="button"
                class="loadout-switch"
                :class="{ on: plugin.enabled }"
                :disabled="!plugin.bundle || !!pluginPending(plugin.name) || !!loadoutRequesting"
                :aria-label="plugin.enabled ? `停用 ${plugin.name}` : `启用 ${plugin.name}`"
                @click="togglePlugin(plugin)"
              >
                <span />
              </button>
              <span v-else class="loadout-lock"><ShieldCheck :size="14" />常驻</span>
              <button
                v-if="!plugin.core"
                type="button"
                class="loadout-remove"
                :disabled="!!pluginPending(plugin.name) || !!loadoutRequesting"
                :title="`卸载 ${plugin.name}`"
                @click="removePlugin(plugin)"
              >
                <Trash2 :size="14" />
              </button>
            </article>
            <p v-if="!loadoutPlugins.length" class="loadout-empty">profile 里还没有插件。</p>

            <form class="loadout-install" @submit.prevent="installPlugin">
              <div class="loadout-install-head">
                <Plus :size="15" />
                <span>安装 DSH 插件</span>
                <em>官方自动对齐 · 第三方需版本 + 风险确认</em>
              </div>
              <div class="loadout-install-row">
                <input
                  v-model="installSpec"
                  type="text"
                  placeholder="@deepseek-ai/dsh-experimental-auto-review 或 @scope/plugin@1.2.3"
                  aria-label="插件 npm 包名"
                  :disabled="!!loadoutRequesting"
                />
                <button type="submit" :disabled="!installSpec.trim() || !!loadoutRequesting || (installIsThirdParty && !installRiskAck)">
                  <Loader2 v-if="loadoutRequesting === 'install'" :size="14" class="spin" />
                  <Plus v-else :size="14" />
                  {{ permissionMode === 'direct' ? '直接安装' : '创建审批' }}
                </button>
              </div>
              <label v-if="installIsThirdParty" class="loadout-risk">
                <input v-model="installRiskAck" type="checkbox" :disabled="!!loadoutRequesting" />
                <span>我确认该第三方包会以 steward 宿主权限在 DSH 进程内加载</span>
              </label>
              <p>官方 bundle 版本自动对齐运行时；第三方包必须带明确版本，安装阶段禁用生命周期脚本。{{ permissionMode === 'direct' ? '完全模式下直接执行并审计。' : '所有变更批准后才执行。' }}</p>
            </form>
          </template>

          <section v-if="loadoutApprovals.length" class="loadout-approvals">
            <div class="loadout-section-head">
              <ShieldCheck :size="15" />
              <span>管理审批</span>
              <em>{{ loadoutApprovals.filter((item) => item.status === 'pending').length }} 条待确认</em>
            </div>
            <article
              v-for="approval in loadoutApprovals"
              :key="approval.token"
              class="loadout-approval"
              :class="approval.status"
            >
              <div class="loadout-approval-top">
                <div>
                  <span class="loadout-approval-kind">{{ toolLabel(approval.tool) }}</span>
                  <strong>{{ approval.summary }}</strong>
                </div>
                <span class="loadout-approval-status">{{ approvalStatusLabel(approval.status) }}</span>
              </div>
              <div v-if="approval.status === 'pending'" class="loadout-approval-actions">
                <button type="button" class="btn ghost" :disabled="isDeciding(approval.token)" @click="decideLoadout(approval, 'reject')">拒绝</button>
                <button type="button" class="btn approve" :disabled="isDeciding(approval.token)" @click="decideLoadout(approval, 'approve')">
                  <Loader2 v-if="isDeciding(approval.token)" :size="13" class="spin" />
                  <CheckCircle2 v-else :size="14" />
                  批准执行
                </button>
              </div>
              <div v-else class="loadout-approval-foot">
                <span v-if="approval.status === 'failed'"><AlertTriangle :size="13" />{{ approval.error || '执行失败' }}</span>
                <span v-else-if="approval.status === 'executed'"><CheckCircle2 :size="13" />已执行</span>
                <span v-else>{{ approvalStatusLabel(approval.status) }}</span>
                <button type="button" @click="dismissLoadoutApproval(approval.token)">收起</button>
              </div>
            </article>
          </section>
        </div>

        <footer class="loadout-foot">
          <ShieldCheck :size="14" />
          <span>技能启停下一轮对话生效；执行权限当前为 {{ permissionMode === 'direct' ? '完全模式（直接执行）' : '审批模式（批准后执行）' }}。</span>
        </footer>
        </aside>
      </Transition>
    </Teleport>

    <Teleport to="body">
      <Transition name="permission-fade">
        <div v-if="permissionOpen" class="permission-scrim" @click.self="permissionOpen = false">
          <section class="permission-modal" role="dialog" aria-modal="true" aria-labelledby="permission-title">
            <header class="permission-head">
              <div>
                <div class="permission-kicker">STEWARD / EXECUTION POLICY</div>
                <h2 id="permission-title">执行权限</h2>
                <p>决定 Steward 的写工具是先生成审批，还是直接执行。切换立即生效。</p>
              </div>
              <button class="permission-close" type="button" title="关闭" @click="permissionOpen = false">
                <X :size="17" />
              </button>
            </header>

            <div class="permission-options">
              <button
                type="button"
                class="permission-option"
                :class="{ active: permissionMode === 'approval' }"
                :disabled="!!permissionSaving"
                @click="setPermission('approval')"
              >
                <span class="permission-option-icon"><ShieldCheck :size="19" /></span>
                <span class="permission-option-copy">
                  <strong>审批模式</strong>
                  <em>下载、删除、配置、服务控制、插件/技能变更，以及文件写入都先生成审批卡。</em>
                </span>
                <Loader2 v-if="permissionSaving === 'approval'" :size="17" class="spin" />
                <CheckCircle2 v-else-if="permissionMode === 'approval'" :size="17" class="permission-check" />
              </button>

              <button
                type="button"
                class="permission-option direct"
                :class="{ active: permissionMode === 'direct' }"
                :disabled="!!permissionSaving"
                @click="setPermission('direct')"
              >
                <span class="permission-option-icon"><Zap :size="19" /></span>
                <span class="permission-option-copy">
                  <strong>完全模式</strong>
                  <em>所有写工具直接执行，不再生成审批卡；下载、删除、覆盖和启停服务立即生效。</em>
                </span>
                <Loader2 v-if="permissionSaving === 'direct'" :size="17" class="spin" />
                <CheckCircle2 v-else-if="permissionMode === 'direct'" :size="17" class="permission-check" />
              </button>
            </div>

            <div class="permission-warning">
              <AlertTriangle :size="15" />
              <span>完全模式会直接修改 L-Port 文件和服务状态，且不再有审批卡兜底。切换后只影响后续工具调用，已完成的操作不会回滚。</span>
            </div>
            <p v-if="permissionError" class="permission-error"><AlertTriangle :size="14" />{{ permissionError }}</p>

            <footer class="permission-foot">
              <span>当前：<strong>{{ permissionMode === 'direct' ? '完全模式' : '审批模式' }}</strong></span>
              <span>设置写入 instance/steward_permission.json，四个 Gunicorn worker 共享。</span>
            </footer>
          </section>
        </div>
      </Transition>
    </Teleport>

    <Teleport to="body">
      <Transition name="memory-fade">
        <div v-if="memoryOpen" class="memory-scrim" @click.self="memoryOpen = false">
          <aside class="memory-drawer" role="dialog" aria-modal="true" aria-labelledby="memory-title">
            <header class="memory-head">
              <div>
                <div class="memory-kicker">STEWARD / LONG-TERM MEMORY</div>
                <h2 id="memory-title">长期记忆</h2>
                <p>青汐跨会话记住的事。插件会在每轮对话自动带上近期记忆，写入和删除以工具实际返回为准。</p>
              </div>
              <button class="memory-close" type="button" title="关闭" @click="memoryOpen = false">
                <X :size="17" />
              </button>
            </header>

            <div class="memory-toolbar">
              <label class="memory-search">
                <Search :size="14" />
                <input v-model="memoryKw" type="search" placeholder="搜索青汐记住的事" />
              </label>
              <button type="button" class="memory-refresh" :disabled="memoryLoading" @click="loadMemory()">
                {{ memoryLoading ? '读取中…' : '刷新' }}
              </button>
              <button v-if="!memoryError" type="button" class="memory-new-btn" @click="startMemoryCreate">
                <Plus :size="14" />新建
              </button>
            </div>

            <p class="memory-intro">
              建议按「【标题】正文」记录，如「【回复风格】先给结论，再给依据」。同一条事实变化请修改原记录，不要重复新建。
            </p>

            <article v-if="memoryCreating" class="memory-card memory-create-card">
              <div class="memory-card-head">
                <span class="mono">NEW MEMORY</span>
                <span class="memory-scope">全局</span>
              </div>
              <input
                v-model="memoryNewTitle"
                class="memory-title-edit"
                maxlength="24"
                placeholder="标题，可留空，如：性格 / 回复风格 / 与主人的关系"
              />
              <textarea
                v-model="memoryNewText"
                class="memory-text-edit"
                rows="4"
                maxlength="2000"
                placeholder="正文：记一件值得以后记住的事，比如偏好、重要经历或已拍板的决定。"
              ></textarea>
              <input v-model="memoryNewTags" class="memory-tags-edit" placeholder="标签，用逗号分隔（可留空）" />
              <div class="memory-actions">
                <button type="button" class="memory-btn primary" :disabled="memoryNewSaving" @click="saveMemoryCreate">
                  {{ memoryNewSaving ? '保存中…' : '保存' }}
                </button>
                <button type="button" class="memory-btn" :disabled="memoryNewSaving" @click="cancelMemoryCreate">取消</button>
              </div>
            </article>

            <p v-if="memoryError" class="memory-empty">{{ memoryError }}</p>
            <p v-else-if="memoryLoading && !memoryRows.length" class="memory-empty">读取中…</p>
            <div v-else-if="!filteredMemory.length && !memoryCreating" class="memory-empty-state">
              <p class="memory-empty">
                {{ memoryKw ? '没有匹配的记忆' : '还没有长期记忆。聊天时让她自己判断，或先写一条。' }}
              </p>
              <button v-if="!memoryKw" type="button" class="memory-btn primary" @click="startMemoryCreate">写一条记忆</button>
            </div>

            <div v-else class="memory-list">
              <article
                v-for="m in filteredMemory"
                :key="m.id"
                class="memory-card"
                :class="{ pinned: !!m.pinned, editing: !!m.editing }"
              >
                <div class="memory-card-head">
                  <span class="mono">#{{ m.id }} · REV {{ m.revision }}</span>
                  <span class="memory-scope">{{ memoryScopeLabel(m.scope) }}</span>
                  <span class="memory-time mono">{{ memoryTime(m.updated_at) }}</span>
                </div>

                <template v-if="m.editing">
                  <input v-model="m.draftTitle" class="memory-title-edit" maxlength="24" placeholder="标题，可留空" />
                  <textarea v-model="m.draftText" class="memory-text-edit" rows="4" maxlength="2000"></textarea>
                  <input v-model="m.draftTags" class="memory-tags-edit" placeholder="标签，用逗号分隔（可留空）" />
                  <div class="memory-actions">
                    <button type="button" class="memory-btn primary" :disabled="m.saving" @click="saveMemory(m)">
                      {{ m.saving ? '保存中…' : '保存' }}
                    </button>
                    <button type="button" class="memory-btn" :disabled="m.saving" @click="cancelMemoryEdit(m)">取消</button>
                  </div>
                </template>

                <template v-else>
                  <p v-if="m.title" class="memory-title">【{{ m.title }}】</p>
                  <p class="memory-text">{{ m.body || m.text }}</p>
                  <div v-if="memoryTags(m.tags).length" class="memory-tags">
                    <span v-for="t in memoryTags(m.tags)" :key="t">{{ t }}</span>
                  </div>
                  <div class="memory-actions">
                    <button type="button" class="memory-btn" @click="startMemoryEdit(m)">编辑</button>
                    <button type="button" class="memory-btn" @click="toggleMemoryPin(m)">
                      {{ m.pinned ? '取消置顶' : '置顶' }}
                    </button>
                    <button type="button" class="memory-btn danger" @click="deleteMemory(m)">删除</button>
                  </div>
                </template>
              </article>
            </div>

            <footer class="memory-foot">
              <Brain :size="14" />
              <span>{{ memoryRows.length ? `共 ${memoryRows.length} 条 · ${memoryPinnedCount} 条置顶` : '记忆库为空' }}</span>
              <span class="mono">DSH / LTM</span>
            </footer>
          </aside>
        </div>
      </Transition>
    </Teleport>

    <Teleport to="body">
      <Transition name="session-delete-modal">
        <div
          v-if="sessionDeleteOpen"
          class="session-delete-scrim"
          @click.self="closeDeleteDialog"
        >
          <section
            ref="deleteDialogPanel"
            class="session-delete-modal"
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="session-delete-title"
            aria-describedby="session-delete-desc"
            tabindex="-1"
            @keydown="onDeleteDialogKeydown"
          >
            <header class="session-delete-head">
              <div class="session-delete-kicker">
                <span class="danger-signal" aria-hidden="true" />
                SESSION / DELETE
              </div>
              <button
                type="button"
                class="session-delete-close"
                title="关闭"
                :disabled="!!deletingSessionId"
                @click="closeDeleteDialog"
              >
                <X :size="16" />
              </button>
            </header>

            <div class="session-delete-body">
              <div class="session-delete-emblem" aria-hidden="true">
                <Trash2 :size="23" />
              </div>
              <div class="session-delete-copy">
                <h2 id="session-delete-title">删除这个会话？</h2>
                <p id="session-delete-desc">
                  这条会话的对话记录与附件会一并移除，其他会话不受影响。
                  删除后无法恢复，也无法从回收站找回。
                </p>

                <div v-if="sessionDeleteTarget" class="session-delete-target">
                  <span class="session-delete-target-label">目标会话</span>
                  <strong>{{ sessionDeleteTarget.title || '未命名会话' }}</strong>
                  <span class="session-delete-target-meta">
                    <span>最后活动 · {{ formatRelative(sessionDeleteTarget.updated_at) }}</span>
                    <span class="session-delete-target-id" :title="sessionDeleteTarget.id">{{ sessionDeleteTarget.id }}</span>
                  </span>
                </div>

                <div v-if="sessionDeleteError" class="session-delete-error" role="alert">
                  <AlertTriangle :size="14" />
                  <span>{{ sessionDeleteError }}</span>
                </div>
              </div>
            </div>

            <footer class="session-delete-foot">
              <span class="session-delete-warning">
                <AlertTriangle :size="13" />
                此操作不可恢复
              </span>
              <div class="session-delete-actions">
                <button
                  type="button"
                  class="session-delete-cancel"
                  :disabled="!!deletingSessionId"
                  @click="closeDeleteDialog"
                >
                  保留会话
                </button>
                <button
                  type="button"
                  class="session-delete-confirm"
                  :disabled="!!deletingSessionId"
                  @click="deleteSessionNow"
                >
                  <Loader2 v-if="deletingSessionId" :size="15" class="spin" />
                  <Trash2 v-else :size="15" />
                  {{ deletingSessionId ? '正在删除…' : '删除会话' }}
                </button>
              </div>
            </footer>
          </section>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  Activity,
  AlertTriangle,
  ArrowUp,
  Blocks,
  Boxes,
  Brain,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CornerDownRight,
  Download,
  FileText,
  GitBranch,
  HardDrive,
  Image as ImageIcon,
  ListChecks,
  Loader2,
  MessageSquare,
  Paperclip,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  ScrollText,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  Upload,
  XCircle,
  X,
  Zap,
} from 'lucide-vue-next'
import { renderStewardMarkdown } from './markdown'
import AgentComposerInput from './AgentComposerInput.vue'
import {
  DEFAULT_STEWARD_PROFILE,
  cancelStewardChatRun,
  createStewardDraftSession,
  createStewardMemory,
  decideStewardApproval,
  deleteStewardAttachment,
  deleteStewardMemory,
  deleteStewardSession,
  getStewardApprovals,
  getStewardJobs,
  getStewardMemory,
  getStewardMessages,
  getStewardPermission,
  getStewardPluginInventory,
  getStewardProfile,
  getStewardSessions,
  getStewardStatus,
  requestStewardPluginInstall,
  requestStewardPluginRemove,
  requestStewardPluginToggle,
  requestStewardSkillRemove,
  requestStewardSkillToggle,
  streamStewardChat,
  updateStewardMemory,
  updateStewardPermission,
  uploadStewardAttachment,
  uploadStewardSkillPackage,
} from '@/core/api/steward'
import type {
  StewardApproval,
  StewardArtifact,
  StewardAttachment,
  StewardJob,
  StewardMemoryRecord,
  StewardPermissionMode,
  StewardPlugin,
  StewardPluginInventory,
  StewardProfile,
  StewardSession,
  StewardSkill,
  StewardStatus,
  StewardStreamEvent,
} from '@/core/api/steward'
import { useStewardActivityStore } from '@/stores/stewardActivityStore'
import { useNotify } from '@/composables/useNotify'

interface TraceStep {
  id: string
  tool: string
  label: string
  status: 'running' | 'done' | 'error'
  argSummary?: string
  preview?: string
  error?: string
}

interface AgentMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  attachments?: StewardAttachment[]
  streaming?: boolean
  hint?: string
  trace?: TraceStep[]
  artifacts?: StewardArtifact[]
  error?: string
  createdAt?: string
}

interface QueuedMessage {
  id: string
  text: string
  attachments: StewardAttachment[]
  sending?: boolean
}

interface MemoryRecord extends StewardMemoryRecord {
  title?: string
  body?: string
  editing?: boolean
  draftTitle?: string
  draftText?: string
  draftTags?: string
  saving?: boolean
}

const disabledMemoryMessage = '长期记忆插件未启用或 profile 不可用。'

const TOOL_LABELS: Record<string, string> = {
  env_health: '环境体检',
  model_inventory: '模型盘点',
  model_files: '模型文件清单',
  model_search: '模型检索',
  workflow_list: '工作流列表',
  workflow_inspect: '工作流诊断',
  queue_status: '队列状态',
  logs_tail: '日志尾部',
  model_download_request: '下载审批',
  model_delete_request: '删除审批',
  workflow_register_request: '注册审批',
  workflow_rescan_request: '重扫审批',
  config_update_request: '配置审批',
  plugin_inventory: '插件盘点',
  plugin_install_request: '安装插件',
  plugin_toggle_request: '启停插件',
  plugin_remove_request: '移除插件',
  skill_toggle_request: '启停技能',
  skill_install_request: '安装技能',
  skill_remove_request: '删除技能',
}

const quickActions = [
  {
    key: 'env',
    label: '体检环境',
    hint: '数据库 · ComfyUI · 模型目录',
    icon: Activity,
    prompt: '帮我检查一下当前环境，重点看数据库、ComfyUI、模型目录和任务队列，并告诉我有没有需要处理的问题。',
  },
  {
    key: 'models',
    label: '盘点模型',
    hint: '按分类看清家底',
    icon: Boxes,
    prompt: '盘点一下当前已缓存的模型资产，按分类给我数量，并指出哪些分类比较空。',
  },
  {
    key: 'workflows',
    label: '工作流模板',
    hint: '列出可诊断的模板',
    icon: GitBranch,
    prompt: '列出当前已注册的工作流模板，告诉我哪些可以诊断，以及参数面单是否完整。',
  },
  {
    key: 'queue',
    label: '看队列',
    hint: '排队 / 执行中 / 失败',
    icon: ListChecks,
    prompt: '现在队列里有排队或执行中的任务吗？如果有失败任务，帮我看看最近失败原因。',
  },
]

const sessions = ref<StewardSession[]>([])
const activeSessionId = ref<string | null>(null)
const route = useRoute()
const activity = useStewardActivityStore()
const notify = useNotify()
const deletingSessionId = ref<string | null>(null)
const sessionDeleteOpen = ref(false)
const sessionDeleteTarget = ref<StewardSession | null>(null)
const sessionDeleteError = ref('')
const deleteDialogPanel = ref<HTMLElement | null>(null)
const messages = ref<AgentMessage[]>([])
const approvals = ref<StewardApproval[]>([])
const jobs = ref<StewardJob[]>([])
const status = ref<StewardStatus | null>(null)
const permissionMode = ref<StewardPermissionMode>('direct')
const permissionOpen = ref(false)
const permissionSaving = ref<StewardPermissionMode | null>(null)
const permissionError = ref('')
const memoryOpen = ref(false)
const memoryLoading = ref(false)
const memoryError = ref('')
const memoryRows = ref<MemoryRecord[]>([])
const memoryKw = ref('')
const memoryCreating = ref(false)
const memoryNewTitle = ref('')
const memoryNewText = ref('')
const memoryNewTags = ref('')
const memoryNewSaving = ref(false)
const agentProfile = ref<StewardProfile>({ ...DEFAULT_STEWARD_PROFILE })
const statusError = ref('')
const pageError = ref('')
const historyLoading = ref(false)
const loading = ref(false)
const inputText = ref('')
const pendingAttachments = ref<StewardAttachment[]>([])
const uploadingAttachments = ref(0)
const queuedMessages = ref<QueuedMessage[]>([])
const queuePaused = ref(false)
const queueResumeReady = ref(false)
const editingQueueId = ref<string | null>(null)
const queueEditText = ref('')
const queueEditInput = ref<HTMLInputElement | null>(null)
const interruptingQueueId = ref<string | null>(null)
const activeRunId = ref<string | null>(null)
let queueResumeTimer: number | undefined
const attachmentInput = ref<HTMLInputElement | null>(null)
const sessionSearch = ref('')
const decidingTokens = ref<string[]>([])
const chatStage = ref<HTMLElement | null>(null)
const chatBottom = ref<HTMLElement | null>(null)
const composerInput = ref<{ focus: () => void; insertImageToken: (attachmentId: number) => void } | null>(null)
const stickToBottom = ref(true)

const SCROLL_MEMORY_KEY = 'lport.agent.scroll.v1'
const LAST_SESSION_KEY = 'lport.agent.last-session.v1'

interface ScrollMemory {
  top: number
  atBottom: boolean
  index: number
  offset: number
  updatedAt: number
}

let scrollSaveTimer: number | undefined
let restoringScroll = false
let restoreTimer: number | undefined

const loadoutOpen = ref(false)
const loadoutTab = ref<'skills' | 'plugins'>('skills')
const loadoutLoading = ref(false)
const loadoutError = ref('')
const loadoutInventory = ref<StewardPluginInventory | null>(null)
const loadoutApprovals = ref<StewardApproval[]>([])
const loadoutRequesting = ref('')
const installSpec = ref('')
const installRiskAck = ref(false)
const skillFile = ref<File | null>(null)
const skillFileInput = ref<HTMLInputElement | null>(null)

let abortController: AbortController | null = null
let activeRunSettled: Promise<void> = Promise.resolve()
let statusTimer: number | undefined
let jobTimer: number | undefined
let historyRequest = 0
let draftSessionPromise: Promise<string> | null = null
let draftSessionId: string | null = null

const MAX_PENDING_ATTACHMENTS = 4
const MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
const IMAGE_EXTENSIONS = ['.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp']
const DOC_EXTENSIONS = ['.txt', '.md', '.csv', '.docx', '.xlsx', '.pdf']
const ATTACHMENT_ACCEPT = [...IMAGE_EXTENSIONS, ...DOC_EXTENSIONS].join(',')

function createRunId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `run_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`
}

const filteredSessions = computed(() => {
  const q = sessionSearch.value.trim().toLowerCase()
  if (!q) return sessions.value
  return sessions.value.filter((session) => (session.title || '').toLowerCase().includes(q))
})

const filteredMemory = computed(() => {
  const keyword = memoryKw.value.trim().toLowerCase()
  if (!keyword) return memoryRows.value
  return memoryRows.value.filter((item) =>
    `${item.text} ${item.tags} ${item.scope}`.toLowerCase().includes(keyword),
  )
})

const memoryPinnedCount = computed(() => memoryRows.value.filter((item) => !!item.pinned).length)

const activeSessionTitle = computed(() => {
  const current = sessions.value.find((session) => session.id === activeSessionId.value)
  return current?.title || '新的资源会话'
})

const pendingApprovalCount = computed(() => approvals.value.filter((item) => item.status === 'pending').length)
const finishedApprovalCount = computed(() => approvals.value.filter((item) => item.status !== 'pending').length)
const loadoutSkills = computed<StewardSkill[]>(() => loadoutInventory.value?.skills ?? [])
const loadoutPlugins = computed<StewardPlugin[]>(() => loadoutInventory.value?.plugins ?? [])
const pendingSkillNames = computed(() => new Set(
  loadoutApprovals.value
    .filter((item) => item.status === 'pending'
      && (item.tool === 'skill_toggle_request' || item.tool === 'skill_remove_request'))
    .map((item) => String(item.details?.name || '')),
))
const installIsThirdParty = computed(() => {
  const spec = installSpec.value.trim()
  return !!spec && !spec.startsWith('@deepseek-ai/dsh-')
})
const pendingPluginNames = computed(() => new Set(
  loadoutApprovals.value
    .filter((item) => item.status === 'pending' && item.tool.startsWith('plugin_'))
    .map((item) => String(item.details?.name || '')),
))
const visibleJobs = computed(() => jobs.value
  .filter((job) => job.status === 'queued' || job.status === 'running')
  .slice(0, 4))
const statusTone = computed(() => {
  if (!status.value) return 'warn'
  const node = status.value.nodes?.find((item) => item.is_active) || status.value.nodes?.[0]
  if (!node) return 'warn'
  return node.status === 'online' ? 'ok' : 'warn'
})
const statusLabel = computed(() => {
  if (!status.value) return statusError.value ? '未连接' : '检测中'
  if (!status.value.model_root?.ok) return '模型目录未挂载'
  if (statusTone.value === 'ok') return '运行正常'
  return '节点需检查'
})

function renderMarkdown(text: string): string {
  return renderStewardMarkdown(text || '')
}

async function copyPlainText(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text)
      return
    } catch {
      // 浏览器未授予剪贴板权限时，退回 textarea 选区复制。
    }
  }
  const area = document.createElement('textarea')
  area.value = text
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.appendChild(area)
  area.select()
  document.execCommand('copy')
  area.remove()
}

function onMarkdownClick(event: MouseEvent) {
  const target = event.target as HTMLElement | null
  const button = target?.closest('.md-copy') as HTMLElement | null
  if (!button) return
  const code = button.closest('.md-code-wrap')?.querySelector('pre code')?.textContent || ''
  if (!code) return
  const previous = button.textContent
  button.textContent = '已复制'
  button.classList.add('copied')
  void copyPlainText(code.replace(/\n$/, '')).finally(() => {
    window.setTimeout(() => {
      button.textContent = previous || '复制'
      button.classList.remove('copied')
    }, 1200)
  })
}

function readScrollMemory(): Record<string, ScrollMemory> {
  try {
    const raw = localStorage.getItem(SCROLL_MEMORY_KEY)
    const parsed = raw ? JSON.parse(raw) : {}
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

function writeScrollMemory(memory: Record<string, ScrollMemory>) {
  try {
    localStorage.setItem(SCROLL_MEMORY_KEY, JSON.stringify(memory))
  } catch {
    // 隐私模式或存储已满时，滚动记忆失效但不影响对话。
  }
}

function rememberLastSession(sessionId: string | null) {
  try {
    if (sessionId) localStorage.setItem(LAST_SESSION_KEY, sessionId)
    else localStorage.removeItem(LAST_SESSION_KEY)
  } catch {
    // ignore
  }
}

function lastSessionId(): string {
  try {
    return localStorage.getItem(LAST_SESSION_KEY) || ''
  } catch {
    return ''
  }
}

function nearestMessageAnchor(stage: HTMLElement): { index: number; offset: number } | null {
  const stageTop = stage.getBoundingClientRect().top
  const nodes = Array.from(stage.querySelectorAll<HTMLElement>('[data-message-index]'))
  for (const node of nodes) {
    const rect = node.getBoundingClientRect()
    if (rect.bottom <= stageTop + 2) continue
    const index = Number(node.dataset.messageIndex)
    if (!Number.isFinite(index)) continue
    return { index, offset: rect.top - stageTop }
  }
  return null
}

function persistScrollPosition(sessionId = activeSessionId.value) {
  const stage = chatStage.value
  if (!stage || !sessionId || restoringScroll) return
  const maxScroll = Math.max(0, stage.scrollHeight - stage.clientHeight)
  const atBottom = maxScroll - stage.scrollTop < 36
  const anchor = atBottom ? null : nearestMessageAnchor(stage)
  const memory = readScrollMemory()
  memory[sessionId] = {
    top: stage.scrollTop,
    atBottom,
    index: anchor?.index ?? -1,
    offset: anchor?.offset ?? 0,
    updatedAt: Date.now(),
  }
  writeScrollMemory(memory)
}

function onChatScroll() {
  const stage = chatStage.value
  if (!stage || restoringScroll) return
  const maxScroll = Math.max(0, stage.scrollHeight - stage.clientHeight)
  stickToBottom.value = maxScroll - stage.scrollTop < 36
  if (scrollSaveTimer !== undefined) window.clearTimeout(scrollSaveTimer)
  scrollSaveTimer = window.setTimeout(() => {
    persistScrollPosition()
    scrollSaveTimer = undefined
  }, 140)
}

function finishScrollRestore(stage: HTMLElement) {
  if (restoreTimer !== undefined) window.clearTimeout(restoreTimer)
  restoreTimer = window.setTimeout(() => {
    restoringScroll = false
    stage.style.scrollBehavior = ''
    restoreTimer = undefined
  }, 220)
}

function restoreScrollPosition(sessionId: string) {
  const stage = chatStage.value
  if (!stage) return
  const saved = readScrollMemory()[sessionId]
  restoringScroll = true
  stage.style.scrollBehavior = 'auto'
  window.clearTimeout(restoreTimer)
  restoreTimer = undefined

  if (!saved || saved.atBottom) {
    stickToBottom.value = true
    nextTick(() => {
      if (activeSessionId.value !== sessionId || !chatStage.value) return
      const current = chatStage.value
      current.scrollTop = current.scrollHeight
      finishScrollRestore(current)
    })
    return
  }

  stickToBottom.value = false
  nextTick(() => {
    if (activeSessionId.value !== sessionId || !chatStage.value) return
    const current = chatStage.value
    const apply = () => {
      const node = saved.index >= 0
        ? current.querySelector<HTMLElement>(`[data-message-index="${saved.index}"]`)
        : null
      if (node) {
        const offset = node.getBoundingClientRect().top - current.getBoundingClientRect().top
        current.scrollTop = Math.max(0, current.scrollTop + offset - saved.offset)
      } else {
        current.scrollTop = Math.min(saved.top, Math.max(0, current.scrollHeight - current.clientHeight))
      }
    }
    apply()
    requestAnimationFrame(apply)
    finishScrollRestore(current)
  })
}

function scrollToBottom(force = false) {
  if (!force && !stickToBottom.value) return
  if (force) stickToBottom.value = true
  nextTick(() => {
    const stage = chatStage.value
    if (!stage) return
    stage.scrollTop = stage.scrollHeight
  })
}

function handlePageHide() {
  persistScrollPosition()
}

function formatRelative(value?: string | null): string {
  if (!value) return ''
  const raw = value.endsWith('Z') || value.includes('+') ? value : `${value}Z`
  const date = new Date(raw)
  if (Number.isNaN(date.getTime())) return ''
  const diff = Date.now() - date.getTime()
  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`
  return `${Math.floor(diff / 86_400_000)} 天前`
}

function formatClock(value?: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

function toolLabel(name: string): string {
  return TOOL_LABELS[name] || name
}

function toolArgSummary(args?: Record<string, unknown>): string {
  if (!args) return ''
  const parts: string[] = []
  const safeKeys = ['query', 'template_id', 'name', 'category', 'filename', 'gpu_id', 'url', 'lines']
  for (const key of safeKeys) {
    const value = args[key]
    if (value === undefined || value === null || value === '') continue
    const text = String(value)
    parts.push(`${key}: ${text.length > 38 ? `${text.slice(0, 38)}…` : text}`)
  }
  return parts.slice(0, 2).join(' · ')
}

function artifactIcon(kind: string) {
  if (kind === 'environment') return Activity
  if (kind === 'models' || kind === 'model_search') return Boxes
  if (kind === 'workflow' || kind === 'workflow_list') return GitBranch
  if (kind === 'queue') return ListChecks
  if (kind === 'logs') return ScrollText
  return Download
}

function artifactKindLabel(kind: string): string {
  const labels: Record<string, string> = {
    environment: '环境体检',
    models: '模型资产',
    model_search: '模型检索',
    workflow: '工作流诊断',
    workflow_list: '模板目录',
    queue: '任务队列',
    logs: '日志',
  }
  return labels[kind] || '资源产物'
}

function artifactChecks(artifact: StewardArtifact): Array<{ name: string; status: string; detail: string }> {
  const checks = artifact.payload?.checks
  return Array.isArray(checks) ? checks.slice(0, 8) : []
}

function artifactCategories(artifact: StewardArtifact): Array<{ name: string; count: number }> {
  const categories = artifact.payload?.categories
  return Array.isArray(categories) ? categories.slice(0, 8) : []
}

function artifactSearchResults(artifact: StewardArtifact): Array<{ id: string; url: string; downloads?: number }> {
  const results = artifact.payload?.results
  return Array.isArray(results) ? results.slice(0, 5) : []
}

function artifactWorkflows(artifact: StewardArtifact): Array<{ id: string; name: string; task_type?: string; param_count?: number }> {
  const items = artifact.payload?.items
  return Array.isArray(items) ? items.slice(0, 8) : []
}

function artifactStringList(artifact: StewardArtifact, key: string): string[] {
  const value = artifact.payload?.[key]
  return Array.isArray(value) ? value.map((item) => String(item)) : []
}

function artifactString(artifact: StewardArtifact, key: string): string {
  const value = artifact.payload?.[key]
  return value === undefined || value === null ? '' : String(value)
}

function artifactSkillNames(artifact: StewardArtifact): string[] {
  const value = artifact.payload?.skills
  if (!Array.isArray(value)) return []
  return value
    .map((item) => {
      if (typeof item === 'string') return item
      if (item && typeof item === 'object' && 'name' in item) return String((item as { name?: unknown }).name || '')
      return ''
    })
    .filter(Boolean)
    .slice(0, 10)
}

function artifactNumber(artifact: StewardArtifact, key: string): number {
  const value = Number(artifact.payload?.[key] ?? 0)
  return Number.isFinite(value) ? value : 0
}

function artifactBool(artifact: StewardArtifact, key: string): boolean {
  return Boolean(artifact.payload?.[key])
}

function artifactArrayLength(artifact: StewardArtifact, key: string): number {
  const value = artifact.payload?.[key]
  return Array.isArray(value) ? value.length : 0
}

function artifactLogLines(artifact: StewardArtifact): string {
  const lines = artifact.payload?.lines
  return Array.isArray(lines) ? lines.slice(-30).join('\n') : '没有日志内容'
}

function approvalDetailRows(approval: StewardApproval): Array<[string, unknown]> {
  const details = approval.details || {}
  const skip = new Set(['workflow_json', 'args', 'url', 'all_files'])
  return Object.entries(details).filter(([key, value]) => !skip.has(key) && value !== null && value !== '').slice(0, 6)
}

function approvalDeleteFiles(approval: StewardApproval): string[] {
  const files = approval.details?.all_files ?? approval.details?.files
  return Array.isArray(files) ? files.map(item => String(item)).filter(Boolean).slice(0, 20) : []
}

function approvalDetailLabel(key: string): string {
  const labels: Record<string, string> = {
    category: '分类',
    filename: '文件',
    target_path: '落盘路径',
    size_bytes: '大小',
    sha256: 'SHA256',
    reason: '理由',
    name: '名称',
    task_type: '任务类型',
    node_count: '节点数',
    param_count: '参数数',
    missing_models: '缺失模型',
    requires_image: '需要图片',
    template_id: '模板 ID',
    gpu_id: '节点',
    changed: '变更',
    spec: '包规格',
    enabled: '启用',
    warning: '风险',
    '文件数': '文件数',
    '可释放': '可释放',
    '分类': '分类',
    '文件': '文件',
    '风险': '风险',
    '理由': '理由',
  }
  return labels[key] || key
}

function formatDetailValue(value: unknown): string {
  if (Array.isArray(value)) return value.length ? value.join(' · ') : '无'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'number' && value > 1_000_000) return `${(value / 1024 ** 2).toFixed(1)} MB`
  if (typeof value === 'object') return JSON.stringify(value)
  const text = String(value)
  return text.length > 80 ? `${text.slice(0, 80)}…` : text
}

function approvalStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    pending: '待确认',
    approved: '已批准',
    executed: '已执行',
    rejected: '已拒绝',
    expired: '已过期',
    failed: '执行失败',
  }
  return labels[status] || status
}

function approvalActionLabel(approval: StewardApproval): string {
  if (approval.tool === 'model_download_request') return '批准下载'
  if (approval.tool === 'model_delete_request') return '批准删除'
  if (approval.tool === 'workflow_register_request') return '批准注册'
  if (approval.tool === 'workflow_rescan_request') return '批准重扫'
  if (approval.tool === 'config_update_request') return '批准修改'
  return '批准执行'
}

function isDeciding(token: string): boolean {
  return decidingTokens.value.includes(token)
}

function removeApproval(token: string) {
  approvals.value = approvals.value.filter((item) => item.token !== token)
}

function clearFinishedApprovals() {
  approvals.value = approvals.value.filter((item) => item.status === 'pending')
}

function addApproval(approval: StewardApproval) {
  // 已结束的审批不是对话内容，留在底部只会挡住输入区；由用户操作后立即移除。
  if (approval.status !== 'pending') {
    removeApproval(approval.token)
    return
  }
  const index = approvals.value.findIndex((item) => item.token === approval.token)
  if (index >= 0) approvals.value[index] = approval
  else approvals.value.unshift(approval)
}

async function loadSessions(): Promise<StewardSession[]> {
  try {
    const list = await getStewardSessions()
    sessions.value = list
    return list
  } catch (error) {
    pageError.value = `会话列表读取失败：${error instanceof Error ? error.message : String(error)}`
    return []
  }
}

async function loadMessages(sessionId: string) {
  const requestId = ++historyRequest
  historyLoading.value = true
  try {
    const list = await getStewardMessages(sessionId)
    if (requestId !== historyRequest) return
    messages.value = list
      .filter((item) => item.role === 'user' || item.role === 'assistant')
      .map((item) => ({
        id: `history_${item.id}`,
        role: item.role as 'user' | 'assistant',
        content: item.content,
        createdAt: item.created_at,
      }))
    restoreScrollPosition(sessionId)
  } catch (error) {
    if (requestId !== historyRequest) return
    pageError.value = `会话记录读取失败：${error instanceof Error ? error.message : String(error)}`
  } finally {
    if (requestId === historyRequest) historyLoading.value = false
  }
}

async function loadApprovals(sessionId: string | null) {
  try {
    approvals.value = await getStewardApprovals(sessionId || undefined, 'pending')
  } catch {
    approvals.value = []
  }
}

function pluginShortName(name: string): string {
  return name.split('/').pop() || name
}

function pluginDescription(plugin: StewardPlugin): string {
  const zh: Record<string, string> = {
    '@deepseek-ai/dsh-base': 'DSH 核心基础层：在空 profile 之上插入核心行，是所有 bundle 的第一层。',
    '@deepseek-ai/dsh-headless': 'DSH 单次执行 bundle：直接运行 Agent / Session，不含 Host、HTTP 或浏览器层。',
    '@deepseek-ai/dsh-experimental-auto-review': '为 Auto 权限预设提供逐工具 LLM 授权复核，降低误放行风险。',
  }
  return zh[plugin.name] || plugin.description || '这个官方 bundle 没有提供说明。'
}

function skillPending(name: string): boolean {
  return pendingSkillNames.value.has(name)
}

function pluginPending(name: string): boolean {
  return pendingPluginNames.value.has(name)
}

async function loadLoadoutInventory() {
  loadoutLoading.value = true
  loadoutError.value = ''
  try {
    loadoutInventory.value = await getStewardPluginInventory()
  } catch (error) {
    loadoutError.value = error instanceof Error ? error.message : String(error)
  } finally {
    loadoutLoading.value = false
  }
}

async function loadLoadoutApprovals() {
  try {
    const pending = await getStewardApprovals(undefined, 'pending')
    loadoutApprovals.value = pending.filter(
      (item) => item.tool.startsWith('plugin_') || item.tool === 'skill_toggle_request',
    )
  } catch {
    loadoutApprovals.value = []
  }
}

async function openLoadout(tab: 'skills' | 'plugins' = 'skills') {
  loadoutOpen.value = true
  loadoutTab.value = tab
  await Promise.all([loadLoadoutInventory(), loadLoadoutApprovals()])
}

async function closeLoadout() {
  loadoutOpen.value = false
  if (activeSessionId.value) await loadApprovals(activeSessionId.value)
}

function trackCreatedApproval(approval: StewardApproval) {
  loadoutApprovals.value = [approval, ...loadoutApprovals.value.filter((item) => item.token !== approval.token)]
  if (approval.session_id && approval.session_id === activeSessionId.value) addApproval(approval)
}

async function toggleSkill(skill: StewardSkill) {
  if (loadoutRequesting.value || skill.core) return
  loadoutError.value = ''
  loadoutRequesting.value = `skill:${skill.name}`
  try {
    const approval = await requestStewardSkillToggle(skill.name, !skill.enabled, activeSessionId.value)
    trackCreatedApproval(approval)
  } catch (error) {
    loadoutError.value = error instanceof Error ? error.message : String(error)
  } finally {
    loadoutRequesting.value = ''
  }
}

async function togglePlugin(plugin: StewardPlugin) {
  if (loadoutRequesting.value || plugin.core || !plugin.bundle) return
  loadoutError.value = ''
  loadoutRequesting.value = `plugin:${plugin.name}`
  try {
    const approval = await requestStewardPluginToggle(plugin.name, !plugin.enabled, activeSessionId.value)
    trackCreatedApproval(approval)
  } catch (error) {
    loadoutError.value = error instanceof Error ? error.message : String(error)
  } finally {
    loadoutRequesting.value = ''
  }
}

async function removePlugin(plugin: StewardPlugin) {
  if (loadoutRequesting.value || plugin.core) return
  loadoutError.value = ''
  loadoutRequesting.value = `remove:${plugin.name}`
  try {
    const approval = await requestStewardPluginRemove(plugin.name, activeSessionId.value)
    trackCreatedApproval(approval)
  } catch (error) {
    loadoutError.value = error instanceof Error ? error.message : String(error)
  } finally {
    loadoutRequesting.value = ''
  }
}

async function removeSkill(skill: StewardSkill) {
  if (loadoutRequesting.value || skill.core) return
  loadoutError.value = ''
  loadoutRequesting.value = `skill-remove:${skill.name}`
  try {
    const approval = await requestStewardSkillRemove(skill.name, activeSessionId.value)
    trackCreatedApproval(approval)
  } catch (error) {
    loadoutError.value = error instanceof Error ? error.message : String(error)
  } finally {
    loadoutRequesting.value = ''
  }
}

function onSkillFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  skillFile.value = input.files?.[0] ?? null
}

async function uploadSkillPackage() {
  const file = skillFile.value
  if (!file || loadoutRequesting.value) return
  if (!file.name.toLowerCase().endsWith('.zip')) {
    loadoutError.value = '只接受 .zip 技能包'
    return
  }
  loadoutError.value = ''
  loadoutRequesting.value = 'skill-upload'
  try {
    const result = await uploadStewardSkillPackage(file, activeSessionId.value)
    trackCreatedApproval(result.approval)
    skillFile.value = null
    if (skillFileInput.value) skillFileInput.value.value = ''
  } catch (error) {
    loadoutError.value = error instanceof Error ? error.message : String(error)
  } finally {
    loadoutRequesting.value = ''
  }
}

async function installPlugin() {
  const spec = installSpec.value.trim()
  if (!spec || loadoutRequesting.value) return
  if (installIsThirdParty.value && !installRiskAck.value) {
    loadoutError.value = '第三方插件需要先勾选宿主权限风险确认'
    return
  }
  loadoutError.value = ''
  loadoutRequesting.value = 'install'
  try {
    const approval = await requestStewardPluginInstall(spec, activeSessionId.value, installRiskAck.value)
    installSpec.value = ''
    installRiskAck.value = false
    trackCreatedApproval(approval)
  } catch (error) {
    loadoutError.value = error instanceof Error ? error.message : String(error)
  } finally {
    loadoutRequesting.value = ''
  }
}

async function decideLoadout(approval: StewardApproval, decision: 'approve' | 'reject') {
  if (isDeciding(approval.token)) return
  decidingTokens.value = [...decidingTokens.value, approval.token]
  loadoutError.value = ''
  try {
    const updated = await decideStewardApproval(approval.token, decision)
    loadoutApprovals.value = loadoutApprovals.value.map((item) => (
      item.token === updated.token ? updated : item
    ))
    addApproval(updated)
    if (updated.status === 'executed') {
      await loadLoadoutInventory()
    } else if (updated.status === 'failed') {
      loadoutError.value = updated.error || '审批执行失败'
    }
  } catch (error) {
    loadoutError.value = `审批执行失败：${error instanceof Error ? error.message : String(error)}`
    await loadLoadoutInventory()
  } finally {
    decidingTokens.value = decidingTokens.value.filter((token) => token !== approval.token)
  }
}

function dismissLoadoutApproval(token: string) {
  loadoutApprovals.value = loadoutApprovals.value.filter((item) => item.token !== token)
}

async function loadJobs() {
  try {
    jobs.value = await getStewardJobs(20)
    ensureJobPolling()
  } catch {
    // 下载作业失败不阻断聊天
  }
}

function ensureJobPolling() {
  const hasActive = jobs.value.some((job) => job.status === 'queued' || job.status === 'running')
  if (hasActive && jobTimer === undefined) {
    jobTimer = window.setInterval(loadJobs, 2000)
  } else if (!hasActive && jobTimer !== undefined) {
    window.clearInterval(jobTimer)
    jobTimer = undefined
  }
}

async function loadProfile() {
  try {
    agentProfile.value = await getStewardProfile()
  } catch {
    // 人格接口不可用时保留本地默认，不阻断管家主流程。
  }
}

async function loadPermission() {
  try {
    const state = await getStewardPermission()
    permissionMode.value = state.mode
    permissionError.value = ''
  } catch (error) {
    permissionError.value = error instanceof Error ? error.message : String(error)
  }
}

async function setPermission(mode: StewardPermissionMode) {
  if (permissionSaving.value || permissionMode.value === mode) {
    permissionOpen.value = false
    return
  }
  permissionSaving.value = mode
  permissionError.value = ''
  try {
    const state = await updateStewardPermission(mode)
    permissionMode.value = state.mode
    permissionOpen.value = false
    notify.success(`执行权限已切换为${state.label}`)
  } catch (error) {
    permissionError.value = error instanceof Error ? error.message : String(error)
  } finally {
    permissionSaving.value = null
  }
}

function memoryTags(tags: string): string[] {
  return String(tags || '').split(/[\s,，]+/).map((item) => item.trim()).filter(Boolean)
}

function memoryParts(text: string): { title: string; body: string } {
  const raw = String(text || '')
  const hit = raw.match(/^【([^】\n]{1,24})】\s*/)
  if (!hit) return { title: '', body: raw }
  return { title: hit[1].trim(), body: raw.slice(hit[0].length).trimStart() }
}

function memoryTitleFromInput(value: string): string {
  return String(value || '').replace(/[【】]/g, '').replace(/\s+/g, ' ').trim().slice(0, 24)
}

function composeMemoryText(title: string, body: string): string {
  const cleanTitle = memoryTitleFromInput(title)
  const cleanBody = String(body || '').trim()
  return cleanTitle ? `【${cleanTitle}】${cleanBody}` : cleanBody
}

function memoryScopeLabel(scopeValue: string): string {
  if (!scopeValue) return '全局'
  return scopeValue.startsWith('directory:') ? '项目' : scopeValue.split(':')[0]
}

function memoryTime(value: number): string {
  const stamp = Number(value || 0)
  if (!stamp) return ''
  const diff = Date.now() - stamp
  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`
  return `${Math.floor(diff / 86_400_000)} 天前`
}

function memoryErrorMessage(error: unknown, fallback: string): string {
  const message = error instanceof Error ? error.message : String(error || '')
  return (message || fallback).slice(0, 180)
}

function normalizeMemoryRecord(record: StewardMemoryRecord): MemoryRecord {
  const rawText = String(record.text || '')
  const parts = memoryParts(rawText)
  return {
    ...record,
    id: Number(record.id),
    text: rawText,
    title: parts.title,
    body: parts.body,
    tags: String(record.tags || ''),
    scope: String(record.scope || ''),
    pinned: !!record.pinned,
    created_at: Number(record.created_at || 0),
    updated_at: Number(record.updated_at || 0),
    last_confirmed_at: Number(record.last_confirmed_at || 0),
    revision: Number(record.revision || 1),
  }
}

function applyMemoryRecord(memory: MemoryRecord, record?: StewardMemoryRecord) {
  if (!record) return
  memory.text = String(record.text ?? memory.text)
  const parts = memoryParts(memory.text)
  memory.title = parts.title
  memory.body = parts.body
  memory.tags = String(record.tags ?? '')
  memory.scope = String(record.scope ?? '')
  memory.pinned = !!record.pinned
  memory.created_at = Number(record.created_at ?? memory.created_at)
  memory.updated_at = Number(record.updated_at ?? memory.updated_at)
  memory.last_confirmed_at = Number(record.last_confirmed_at ?? memory.last_confirmed_at)
  memory.revision = Number(record.revision ?? memory.revision)
  memory.editing = false
  memory.saving = false
  memory.draftTitle = undefined
  memory.draftText = undefined
  memory.draftTags = undefined
}

async function loadMemory(silent = false) {
  if (memoryLoading.value) return
  memoryLoading.value = true
  memoryError.value = ''
  try {
    const data = await getStewardMemory()
    if (!data.enabled) {
      memoryRows.value = []
      memoryError.value = disabledMemoryMessage
      return
    }
    memoryRows.value = (data.records || []).map(normalizeMemoryRecord)
  } catch (error) {
    memoryRows.value = []
    memoryError.value = memoryErrorMessage(error, '记忆库读取失败')
    if (!silent) notify.error(memoryError.value)
  } finally {
    memoryLoading.value = false
  }
}

function openMemory() {
  memoryOpen.value = true
  void loadMemory()
}

function startMemoryCreate() {
  memoryCreating.value = true
  memoryNewTitle.value = ''
  memoryNewText.value = ''
  memoryNewTags.value = ''
}

function cancelMemoryCreate() {
  memoryCreating.value = false
  memoryNewSaving.value = false
  memoryNewTitle.value = ''
  memoryNewText.value = ''
  memoryNewTags.value = ''
}

async function saveMemoryCreate() {
  const body = memoryNewText.value.trim()
  if (!body) {
    notify.warning('记忆正文不能为空')
    return
  }
  if (memoryNewSaving.value) return
  memoryNewSaving.value = true
  try {
    const record = await createStewardMemory({
      text: composeMemoryText(memoryNewTitle.value, body),
      tags: memoryNewTags.value.split(',').map((item) => item.trim()).filter(Boolean),
    })
    memoryRows.value = [normalizeMemoryRecord(record), ...memoryRows.value]
    cancelMemoryCreate()
    notify.success('已写入长期记忆')
  } catch (error) {
    notify.error(memoryErrorMessage(error, '新建记忆失败'))
  } finally {
    memoryNewSaving.value = false
  }
}

function startMemoryEdit(memory: MemoryRecord) {
  memory.editing = true
  memory.draftTitle = memory.title || ''
  memory.draftText = memory.body || memory.text
  memory.draftTags = memoryTags(memory.tags).join(', ')
}

function cancelMemoryEdit(memory: MemoryRecord) {
  memory.editing = false
  memory.saving = false
  memory.draftTitle = undefined
  memory.draftText = undefined
  memory.draftTags = undefined
}

async function saveMemory(memory: MemoryRecord) {
  const body = String(memory.draftText || '').trim()
  if (!body) {
    notify.warning('记忆正文不能为空')
    return
  }
  if (memory.saving) return
  const text = composeMemoryText(memory.draftTitle || '', body)
  const tags = String(memory.draftTags || '').split(',').map((item) => item.trim()).filter(Boolean)
  const normalizedTags = tags.map((item) => item.toLowerCase().replace(/\s+/g, '-')).join(' ')
  if (text === memory.text && normalizedTags === memory.tags) {
    cancelMemoryEdit(memory)
    return
  }
  memory.saving = true
  try {
    const record = await updateStewardMemory(memory.id, {
      text,
      tags,
      expected_revision: memory.revision,
    })
    applyMemoryRecord(memory, record)
    notify.success('已更新这条记忆')
  } catch (error) {
    notify.error(memoryErrorMessage(error, '记忆保存失败'))
    await loadMemory(true)
  } finally {
    memory.saving = false
  }
}

async function toggleMemoryPin(memory: MemoryRecord) {
  try {
    const record = await updateStewardMemory(memory.id, {
      pinned: !memory.pinned,
      expected_revision: memory.revision,
    })
    applyMemoryRecord(memory, record)
  } catch (error) {
    notify.error(memoryErrorMessage(error, '置顶操作失败'))
    await loadMemory(true)
  }
}

async function deleteMemory(memory: MemoryRecord) {
  const approved = await notify.confirm(
    '删除这条记忆？',
    `删除记忆 #${memory.id} 后，青汐不会再拿它来回答。`,
    { positiveText: '删除', negativeText: '取消' },
  )
  if (!approved) return
  try {
    await deleteStewardMemory(memory.id, memory.revision)
    memoryRows.value = memoryRows.value.filter((item) => item.id !== memory.id)
    notify.success('已删除这条记忆')
  } catch (error) {
    notify.error(memoryErrorMessage(error, '删除记忆失败'))
    await loadMemory(true)
  }
}

async function refreshStatus() {
  try {
    status.value = await getStewardStatus()
    statusError.value = ''
  } catch (error) {
    statusError.value = error instanceof Error ? error.message : String(error)
  }
}

async function selectSession(sessionId: string) {
  discardQueuedMessages()
  if (loading.value) stop()
  if (activeSessionId.value === sessionId && messages.value.length) return
  if (activeSessionId.value && activeSessionId.value !== sessionId) {
    persistScrollPosition(activeSessionId.value)
    discardPendingAttachments()
  }
  activeSessionId.value = sessionId
  pageError.value = ''
  rememberLastSession(sessionId)
  await Promise.all([loadMessages(sessionId), loadApprovals(sessionId)])
}

function newChat() {
  discardQueuedMessages()
  if (loading.value) stop()
  if (activeSessionId.value) persistScrollPosition(activeSessionId.value)
  discardPendingAttachments()
  activeSessionId.value = null
  messages.value = []
  approvals.value = []
  pageError.value = ''
  inputText.value = ''
  historyRequest += 1
  rememberLastSession(null)
  stickToBottom.value = true
  nextTick(() => {
    if (chatStage.value) chatStage.value.scrollTop = 0
    composerInput.value?.focus()
  })
}

function newDraftSessionId(): string {
  const random = typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID().replace(/-/g, '').slice(0, 16)
    : Math.random().toString(36).slice(2, 18).padEnd(16, '0')
  return `steward_${random}`
}

async function ensureDraftSession(): Promise<string> {
  if (activeSessionId.value) return activeSessionId.value
  if (draftSessionPromise) return draftSessionPromise
  draftSessionPromise = (async () => {
    const session = await createStewardDraftSession(newDraftSessionId())
    sessions.value = [session, ...sessions.value.filter((item) => item.id !== session.id)]
    draftSessionId = session.id
    activeSessionId.value = session.id
    rememberLastSession(session.id)
    messages.value = []
    approvals.value = []
    pageError.value = ''
    historyRequest += 1
    return session.id
  })()
  try {
    return await draftSessionPromise
  } finally {
    draftSessionPromise = null
  }
}

function attachmentExtension(file: File): string {
  const name = file.name.toLowerCase()
  const dot = name.lastIndexOf('.')
  return dot >= 0 ? name.slice(dot) : ''
}

function pickAttachment() {
  attachmentInput.value?.click()
}

async function onAttachmentPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files || [])
  input.value = ''
  if (!files.length) return

  const room = MAX_PENDING_ATTACHMENTS - pendingAttachments.value.length - uploadingAttachments.value
  if (room <= 0) {
    notify.warning(`一条消息最多附带 ${MAX_PENDING_ATTACHMENTS} 个附件。`)
    return
  }
  if (files.length > room) {
    notify.warning(`最多还能添加 ${room} 个附件，多余的已忽略。`)
  }

  for (const file of files.slice(0, room)) {
    const ext = attachmentExtension(file)
    if (!IMAGE_EXTENSIONS.includes(ext) && !DOC_EXTENSIONS.includes(ext)) {
      notify.error(`不支持的文件类型：${file.name}。可上传图片、PDF、Word、Excel、CSV、TXT、MD。`)
      continue
    }
    if (file.size > MAX_ATTACHMENT_BYTES) {
      notify.error(`「${file.name}」超过 20MB，无法上传。`)
      continue
    }

    uploadingAttachments.value += 1
    try {
      const sessionId = await ensureDraftSession()
      const attachment = await uploadStewardAttachment(sessionId, file)
      if (activeSessionId.value === sessionId) {
        pendingAttachments.value = [...pendingAttachments.value, attachment]
      } else {
        // 上传途中切换了会话：文件已经落库，清掉，避免变成无主的待发附件。
        void deleteStewardAttachment(sessionId, attachment.id).catch(() => {})
      }
    } catch (error) {
      notify.error(`「${file.name}」上传失败：${error instanceof Error ? error.message : String(error)}`)
    } finally {
      uploadingAttachments.value -= 1
    }
  }
  nextTick(() => composerInput.value?.focus())
}

function pendingAttachmentLabel(attachment: StewardAttachment): string {
  if (attachment.kind !== 'image') return '文档'
  const index = pendingAttachments.value
    .filter((item) => item.kind === 'image')
    .findIndex((item) => item.id === attachment.id)
  return index >= 0 ? `@图片${index + 1}` : '图片'
}

function insertPendingImage(attachment: StewardAttachment) {
  if (attachment.kind !== 'image') return
  composerInput.value?.insertImageToken(attachment.id)
  composerInput.value?.focus()
}

async function removePendingAttachment(attachment: StewardAttachment) {
  pendingAttachments.value = pendingAttachments.value.filter((item) => item.id !== attachment.id)
  const sessionId = activeSessionId.value
  if (!sessionId) return
  try {
    await deleteStewardAttachment(sessionId, attachment.id)
  } catch (error) {
    notify.warning(`附件已从输入区移除，但清理服务器文件失败：${error instanceof Error ? error.message : String(error)}`)
  }

  // 草稿会话只靠附件存在；最后一个附件被移除、又没有消息时，一并收回，
  // 避免侧栏留下一个无法继续的空白“新对话”。
  if (
    !pendingAttachments.value.length
    && !messages.value.length
    && draftSessionId === sessionId
  ) {
    try {
      await deleteStewardSession(sessionId)
      sessions.value = sessions.value.filter((item) => item.id !== sessionId)
      if (activeSessionId.value === sessionId) activeSessionId.value = null
      draftSessionId = null
      historyRequest += 1
      nextTick(() => composerInput.value?.focus())
    } catch (error) {
      notify.warning(`草稿会话清理失败：${error instanceof Error ? error.message : String(error)}`)
    }
  }
}

function discardPendingAttachments(deleteOnServer = true) {
  const sessionId = activeSessionId.value
  const items = pendingAttachments.value
  const shouldDropDraft = (
    deleteOnServer
    && sessionId === draftSessionId
    && !messages.value.length
  )
  pendingAttachments.value = []
  draftSessionId = null
  if (!deleteOnServer || !sessionId) return
  for (const item of items) {
    void deleteStewardAttachment(sessionId, item.id).catch(() => {})
  }
  if (!shouldDropDraft) return
  void deleteStewardSession(sessionId)
    .then(() => {
      sessions.value = sessions.value.filter((item) => item.id !== sessionId)
      if (activeSessionId.value === sessionId) activeSessionId.value = null
    })
    .catch(() => {})
}

function removeSession(session: StewardSession) {
  if (deletingSessionId.value) return
  if (
    (activity.running && activity.sessionId === session.id)
    || (loading.value && activeSessionId.value === session.id)
  ) {
    notify.warning('该会话正在执行任务，请先停止或等待完成后再删除。')
    return
  }
  sessionDeleteError.value = ''
  sessionDeleteTarget.value = session
  sessionDeleteOpen.value = true
  nextTick(() => deleteDialogPanel.value?.focus())
}

function closeDeleteDialog() {
  if (deletingSessionId.value) return
  sessionDeleteOpen.value = false
  sessionDeleteTarget.value = null
  sessionDeleteError.value = ''
}

function onDeleteDialogKeydown(event: KeyboardEvent) {
  if (event.key !== 'Tab') return
  const panel = deleteDialogPanel.value
  if (!panel) return
  const focusables = Array.from(panel.querySelectorAll<HTMLButtonElement>('button:not(:disabled)'))
  if (!focusables.length) return
  const first = focusables[0]
  const last = focusables[focusables.length - 1]
  const active = document.activeElement
  if (event.shiftKey && (active === first || active === panel)) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && active === last) {
    event.preventDefault()
    first.focus()
  }
}

async function deleteSessionNow() {
  const session = sessionDeleteTarget.value
  if (!session || deletingSessionId.value) return
  if (
    (activity.running && activity.sessionId === session.id)
    || (loading.value && activeSessionId.value === session.id)
  ) {
    sessionDeleteError.value = '该会话正在执行任务，请先停止或等待完成后再删除。'
    return
  }

  sessionDeleteError.value = ''
  deletingSessionId.value = session.id
  try {
    await deleteStewardSession(session.id)
    sessions.value = sessions.value.filter((item) => item.id !== session.id)
    if (draftSessionId === session.id) draftSessionId = null
    if (activeSessionId.value === session.id) {
      pendingAttachments.value = []
      const next = sessions.value[0]
      if (next) await selectSession(next.id)
      else newChat()
    }
    deletingSessionId.value = null
    closeDeleteDialog()
    notify.success('会话已删除')
  } catch (error) {
    sessionDeleteError.value = `删除失败：${error instanceof Error ? error.message : String(error)}`
    notify.error('删除会话失败，请稍后重试')
  } finally {
    deletingSessionId.value = null
  }
}

function enqueueMessage(text: string, attachments: StewardAttachment[]) {
  queuedMessages.value.push({
    id: `queued_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
    text,
    attachments,
    sending: false,
  })
}

function removeQueuedMessage(id: string) {
  if (editingQueueId.value === id) cancelQueueEdit()
  queuedMessages.value = queuedMessages.value.filter((item) => item.id !== id)
  if (!queuedMessages.value.length) {
    clearQueueResumeTimer()
    queuePaused.value = false
    queueResumeReady.value = false
  }
}

function beginQueueEdit(item: QueuedMessage) {
  if (interruptingQueueId.value || item.sending) return
  editingQueueId.value = item.id
  queueEditText.value = item.text
  nextTick(() => {
    queueEditInput.value?.focus()
    queueEditInput.value?.select()
  })
}

// v-for 里的字符串 ref 会变成数组；用函数 ref 固定拿当前编辑框。
function bindQueueEditInput(el: unknown) {
  queueEditInput.value = el instanceof HTMLInputElement ? el : null
}

function commitQueueEdit(item: QueuedMessage) {
  if (editingQueueId.value !== item.id) return
  const nextText = queueEditText.value.trim()
  editingQueueId.value = null
  queueEditText.value = ''
  if (!nextText && !item.attachments.length) return
  item.text = nextText || '请查看本轮上传的资料。'
  // 编辑期间自动续发会让用户没保存的草稿被旧内容抢先发出去，
  // 所以保存后再补一次续发。
  if (!loading.value && !activity.running && !queuePaused.value) flushQueuedMessage()
}

function cancelQueueEdit() {
  editingQueueId.value = null
  queueEditText.value = ''
}

function cancelQueueEditAndResume() {
  cancelQueueEdit()
  // 编辑期间自动续发被暂停；放弃编辑后要把这口气接上。
  if (!loading.value && !activity.running && !queuePaused.value) flushQueuedMessage()
}

function clearQueueResumeTimer() {
  if (queueResumeTimer !== undefined) {
    window.clearTimeout(queueResumeTimer)
    queueResumeTimer = undefined
  }
}

function pauseQueue(cooldownMs = 0) {
  clearQueueResumeTimer()
  if (!queuedMessages.value.length) {
    queuePaused.value = false
    queueResumeReady.value = false
    return
  }
  queuePaused.value = true
  queueResumeReady.value = cooldownMs <= 0
  if (cooldownMs > 0) {
    queueResumeTimer = window.setTimeout(() => {
      queueResumeReady.value = true
      queueResumeTimer = undefined
    }, cooldownMs)
  }
}

function clearQueuedMessages() {
  if (interruptingQueueId.value) return
  cancelQueueEdit()
  clearQueueResumeTimer()
  queuedMessages.value = []
  queuePaused.value = false
  queueResumeReady.value = false
}

function discardQueuedMessages() {
  clearQueueResumeTimer()
  queuedMessages.value = []
  queuePaused.value = false
  queueResumeReady.value = false
  editingQueueId.value = null
  queueEditText.value = ''
  interruptingQueueId.value = null
}

function resumeQueuedMessages() {
  if (loading.value || activity.running || editingQueueId.value || !queueResumeReady.value) return
  clearQueueResumeTimer()
  queuePaused.value = false
  queueResumeReady.value = false
  flushQueuedMessage()
}

function flushQueuedMessage() {
  if (
    queuePaused.value
    || loading.value
    || activity.running
    || interruptingQueueId.value
    || editingQueueId.value
    || !queuedMessages.value.length
  ) return
  const next = queuedMessages.value.find((item) => !item.sending)
  if (!next) return
  queuedMessages.value = queuedMessages.value.filter((item) => item.id !== next.id)
  void startMessage(next.text, next.attachments, false)
}

async function waitForRunSettle(timeoutMs = 3000) {
  await Promise.race([
    activeRunSettled,
    new Promise<void>((resolve) => window.setTimeout(resolve, timeoutMs)),
  ])
}

async function sendQueuedNow(item: QueuedMessage) {
  if (interruptingQueueId.value || item.sending) return
  const sessionId = activeSessionId.value
  const runId = activeRunId.value
  const busy = loading.value || activity.running
  if (busy && !runId) {
    notify.warning('当前轮不在本页发起，请先停止后再立即发送。')
    return
  }

  interruptingQueueId.value = item.id
  item.sending = true
  let removed = false
  let started = false
  try {
    if (busy && runId) {
      const result = await cancelStewardChatRun(runId, sessionId)
      if (!result.finished) {
        throw new Error('当前轮仍在退出，请稍后重试')
      }
      // 取消接口返回时后台线程已释放会话锁；再收掉本地 SSE，
      // 避免旧流的 finally 和新一轮抢 loading 状态。
      stop()
      await waitForRunSettle()
    }

    if (activeSessionId.value !== sessionId) return
    if (!queuedMessages.value.some((queued) => queued.id === item.id)) return

    removeQueuedMessage(item.id)
    removed = true
    void startMessage(item.text, item.attachments, false).catch((error) => {
      notify.error(`发送失败：${error instanceof Error ? error.message : String(error)}`)
    })
    // startMessage 会在第一个 await 前同步置 loading；没置上说明没被接住。
    started = loading.value
    if (!started) {
      enqueueMessage(item.text, item.attachments)
      removed = false
      notify.warning('当前轮尚未结束，消息已保留在缓冲区。')
    }
  } catch (error) {
    notify.error(`立即发送失败：${error instanceof Error ? error.message : String(error)}`)
    pauseQueue(0)
  } finally {
    if (removed && !started && !queuedMessages.value.some((queued) => queued.id === item.id)) {
      enqueueMessage(item.text, item.attachments)
    }
    if (interruptingQueueId.value === item.id) interruptingQueueId.value = null
    const current = queuedMessages.value.find((queued) => queued.id === item.id)
    if (current) current.sending = false
  }
}

async function send(preset?: string) {
  const typed = (preset ?? inputText.value).trim()
  const attachments = pendingAttachments.value.slice()
  const text = typed || (attachments.length ? '请查看本轮上传的资料。' : '')
  if (!text || uploadingAttachments.value > 0) return

  if (loading.value || activity.running) {
    enqueueMessage(text, attachments)
    pendingAttachments.value = []
    if (preset === undefined) inputText.value = ''
    scrollToBottom(true)
    return
  }

  pendingAttachments.value = []
  await startMessage(text, attachments, preset === undefined)
}

async function startMessage(text: string, attachments: StewardAttachment[], clearInput: boolean) {
  if (!text || loading.value || activity.running || uploadingAttachments.value > 0) return
  const attachmentIds = attachments.map((item) => item.id)
  const controller = new AbortController()
  if (!activity.begin(controller, activeSessionId.value)) return
  const runId = createRunId()
  activeRunId.value = runId
  const runSettlement: { resolve?: () => void } = {}
  activeRunSettled = new Promise<void>((resolve) => {
    runSettlement.resolve = resolve
  })
  abortController = controller
  clearQueueResumeTimer()
  queuePaused.value = false
  queueResumeReady.value = false
  clearFinishedApprovals()
  if (draftSessionId === activeSessionId.value) draftSessionId = null
  const sentAttachments = attachments
  if (clearInput) {
    inputText.value = ''
  }
  pageError.value = ''
  const assistantId = `assistant_${Date.now()}`
  messages.value.push({
    id: `user_${Date.now()}`,
    role: 'user',
    content: text,
    attachments: sentAttachments,
    createdAt: new Date().toISOString(),
  })
  messages.value.push({
    id: assistantId,
    role: 'assistant',
    content: '',
    streaming: true,
    hint: '正在读取 L-Port 资源状态',
    trace: [],
    artifacts: [],
    createdAt: new Date().toISOString(),
  })
  loading.value = true
  scrollToBottom(true)

  const patchAssistant = (patch: Partial<AgentMessage>) => {
    const msg = messages.value.find((item) => item.id === assistantId)
    if (msg) Object.assign(msg, patch)
  }
  const assistant = () => messages.value.find((item) => item.id === assistantId)

  const handleEvent = (event: StewardStreamEvent) => {
    if (event.type === 'section') {
      patchAssistant({ hint: event.section })
      activity.setHint(event.section)
    } else if (event.type === 'tool_start') {
      const msg = assistant()
      if (msg) {
        msg.trace = msg.trace || []
        msg.trace.push({
          id: `${event.tool}_${Date.now()}_${msg.trace.length}`,
          tool: event.tool,
          label: toolLabel(event.tool),
          status: 'running',
          argSummary: toolArgSummary(event.args),
        })
        msg.hint = `正在调用 ${toolLabel(event.tool)}`
      }
      activity.noteTool(toolLabel(event.tool))
    } else if (event.type === 'tool_end' || event.type === 'tool_error') {
      const msg = assistant()
      const step = [...(msg?.trace || [])].reverse().find((item) => item.tool === event.tool && item.status === 'running')
      if (step) {
        step.status = event.type === 'tool_end' ? 'done' : 'error'
        if (event.type === 'tool_end') step.preview = event.result_preview
        else step.error = event.error
      }
      activity.setHint(event.type === 'tool_end' ? '工具结果已返回' : '工具调用失败')
    } else if (event.type === 'artifact') {
      const msg = assistant()
      if (msg) {
        msg.artifacts = msg.artifacts || []
        msg.artifacts.push({
          kind: event.kind,
          title: event.title,
          summary: event.summary,
          payload: event.payload,
        })
      }
    } else if (event.type === 'approval') {
      addApproval(event.approval)
      activity.noteApproval(event.approval.token)
    } else if (event.type === 'chunk') {
      const msg = assistant()
      if (msg) {
        msg.content = `${msg.content}${event.text}`
        msg.hint = ''
        scrollToBottom()
      }
      activity.appendPreview(event.text)
    } else if (event.type === 'done') {
      streamOutcome = 'done'
      const msg = assistant()
      if (msg) {
        msg.content = event.reply || msg.content
        msg.streaming = false
        msg.hint = ''
      }
      activeSessionId.value = event.session_id
      for (const approval of event.approvals || []) addApproval(approval)
      activity.complete(event.session_id, event.reply)
      void loadSessions()
      void refreshStatus()
      scrollToBottom()
    } else if (event.type === 'cancelled') {
      streamOutcome = 'stopped'
      patchAssistant({ streaming: false, hint: '' })
      activity.stop()
    } else if (event.type === 'error') {
      const msg = assistant()
      if (msg) {
        msg.streaming = false
        msg.error = event.error
      }
      pageError.value = event.error
      activity.fail(event.error)
    }
  }

  let streamOutcome: 'done' | 'error' | 'stopped' = 'error'

  try {
    await streamStewardChat(
      {
        message: text,
        session_id: activeSessionId.value,
        attachment_ids: attachmentIds,
        run_id: runId,
      },
      handleEvent,
      abortController.signal,
    )
  } catch (error) {
    if ((error as Error).name === 'AbortError') {
      streamOutcome = 'stopped'
      patchAssistant({ streaming: false, hint: '' })
      activity.stop()
    } else {
      streamOutcome = 'error'
      const message = error instanceof Error ? error.message : String(error)
      patchAssistant({ streaming: false, hint: '', error: message })
      pageError.value = message
      activity.fail(message)
    }
  } finally {
    loading.value = false
    abortController = null
    if (activeRunId.value === runId) activeRunId.value = null
    runSettlement.resolve?.()
    if (activity.running) activity.fail('对话流已结束，但没有收到完成事件')
    void refreshStatus()
    void loadSessions()
    void loadJobs()
    scrollToBottom()
    if (queuedMessages.value.length) {
      if ((streamOutcome as string) === 'done') {
        clearQueueResumeTimer()
        queuePaused.value = false
        queueResumeReady.value = false
        flushQueuedMessage()
      } else {
        pauseQueue((streamOutcome as string) === 'stopped' ? 3000 : 0)
      }
    } else {
      pauseQueue(0)
    }
  }
}

function stop() {
  if (activity.running) activity.stop()
  abortController?.abort()
  abortController = null
  loading.value = false
  if (queuedMessages.value.length) pauseQueue(3000)
  const last = [...messages.value].reverse().find((item) => item.role === 'assistant' && item.streaming)
  if (last) {
    last.streaming = false
    last.hint = ''
  }
}

async function decide(approval: StewardApproval, decision: 'approve' | 'reject') {
  if (isDeciding(approval.token)) return
  decidingTokens.value = [...decidingTokens.value, approval.token]
  try {
    const updated = await decideStewardApproval(approval.token, decision)
    if (updated.result && typeof updated.result === 'object') {
      const possibleJob = updated.result as Record<string, unknown>
      if (typeof possibleJob.id === 'string' && possibleJob.id.startsWith('stewardjob_')) {
        await loadJobs()
      }
    }
    await refreshStatus()
    if (decision === 'reject') {
      notify.success('已拒绝审批')
    } else if (updated.status === 'executed') {
      notify.success('审批已执行')
    } else {
      notify.warning(updated.error || '审批未执行完成')
    }
    // 审批结束后不再占据对话底部；完整结果仍保留在审批账本里。
    removeApproval(approval.token)
  } catch (error) {
    const text = error instanceof Error ? error.message : String(error)
    pageError.value = `审批执行失败：${text}`
    notify.error(`审批执行失败：${text}`)
  } finally {
    decidingTokens.value = decidingTokens.value.filter((token) => token !== approval.token)
  }
}

function jobFileName(job: StewardJob): string {
  return String(job.payload?.filename || job.payload?.path || job.id)
}

function jobStatusLabel(value: string): string {
  const labels: Record<string, string> = {
    queued: '排队',
    running: '下载中',
    completed: '已完成',
    failed: '失败',
    cancelled: '已取消',
  }
  return labels[value] || value
}

function jobPercent(job: StewardJob): number {
  const value = Number(job.progress?.percent ?? 0)
  if (job.status === 'completed') return 100
  return Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0))
}

function jobProgressText(job: StewardJob): string {
  if (job.status === 'completed') return '已落盘'
  if (job.status === 'failed') return '下载失败'
  const total = Number(job.progress?.total || 0)
  const bytes = Number(job.progress?.bytes || 0)
  if (!total) return '准备中'
  return `${(bytes / 1024 ** 2).toFixed(1)} / ${(total / 1024 ** 2).toFixed(1)} MB`
}

function onGlobalPointerDown(event: PointerEvent) {
  if (!loadoutOpen.value) return
  const target = event.target as Element | null
  if (target?.closest('.loadout-float, .composer-tools, .loadout-entry')) return
  void closeLoadout()
}

watch(sessionDeleteOpen, (deleteVisible) => {
  document.body.style.overflow = deleteVisible ? 'hidden' : ''
})

function onGlobalKeydown(event: KeyboardEvent) {
  if (event.key !== 'Escape') return
  if (sessionDeleteOpen.value) {
    closeDeleteDialog()
  } else if (loadoutOpen.value) {
    void closeLoadout()
  } else if (permissionOpen.value) {
    permissionOpen.value = false
  } else if (memoryOpen.value) {
    memoryOpen.value = false
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onGlobalKeydown)
  window.addEventListener('pointerdown', onGlobalPointerDown)
  window.addEventListener('pagehide', handlePageHide)
  activity.setForeground(true)
  activity.markRead()
  await Promise.all([refreshStatus(), loadJobs(), loadProfile(), loadPermission(), loadMemory(true)])
  const list = await loadSessions()
  const requestedSession = typeof route.query.session === 'string' ? route.query.session : ''
  const rememberedSession = lastSessionId()
  const targetSession = requestedSession
    || (activity.running ? activity.sessionId : '')
    || (rememberedSession && list.some((item) => item.id === rememberedSession) ? rememberedSession : '')
    || list[0]?.id
    || ''
  if (targetSession) {
    await selectSession(targetSession)
  }
  statusTimer = window.setInterval(refreshStatus, 25_000)
})

watch(() => activity.status, async (status) => {
  if (status !== 'done' || loading.value) return
  const backgroundSession = activity.sessionId
  if (!backgroundSession) return
  if (activeSessionId.value && activeSessionId.value !== backgroundSession) return
  activeSessionId.value = backgroundSession
  rememberLastSession(backgroundSession)
  await Promise.all([loadMessages(backgroundSession), loadApprovals(backgroundSession)])
  await loadSessions()
})

onUnmounted(() => {
  persistScrollPosition()
  window.removeEventListener('keydown', onGlobalKeydown)
  window.removeEventListener('pointerdown', onGlobalPointerDown)
  window.removeEventListener('pagehide', handlePageHide)
  document.body.style.overflow = ''
  activity.setForeground(false)
  if (statusTimer !== undefined) window.clearInterval(statusTimer)
  if (jobTimer !== undefined) window.clearInterval(jobTimer)
  if (scrollSaveTimer !== undefined) window.clearTimeout(scrollSaveTimer)
  if (restoreTimer !== undefined) window.clearTimeout(restoreTimer)
})
</script>

<style scoped>
.steward-shell {
  --steward-line: rgba(190, 255, 245, 0.085);
  --steward-line-strong: rgba(45, 212, 191, 0.26);
  --steward-muted: rgba(228, 241, 238, 0.62);
  --steward-faint: rgba(228, 241, 238, 0.35);
  --steward-teal: #35ddcb;
  --steward-teal-deep: #0f9f92;
  --steward-amber: #f3c969;
  position: relative;
  display: flex;
  height: 100dvh;
  min-height: 640px;
  overflow: hidden;
  color: var(--color-text-primary);
  background:
    radial-gradient(ellipse at 74% -12%, rgba(24, 199, 178, 0.16), transparent 38rem),
    radial-gradient(ellipse at 3% 92%, rgba(9, 125, 116, 0.11), transparent 34rem),
    linear-gradient(180deg, #080b0b 0%, #090e0e 52%, #080b0b 100%);
  font-family: var(--font-family-sans);
}

.steward-shell::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0.32;
  background-image: radial-gradient(rgba(196, 255, 245, 0.12) 0.65px, transparent 0.65px);
  background-size: 28px 28px;
  mask-image: radial-gradient(ellipse at 58% 22%, #000 0%, transparent 72%);
}

.steward-sidebar {
  position: relative;
  z-index: 1;
  width: 304px;
  flex: 0 0 304px;
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 24px 18px 18px;
  background:
    linear-gradient(180deg, rgba(19, 26, 25, 0.9), rgba(10, 14, 14, 0.82));
  border-right: 1px solid var(--steward-line);
  backdrop-filter: blur(22px);
}

.brand-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 4px 24px;
}

.brand-lockup {
  display: flex;
  align-items: center;
  gap: 11px;
}

.brand-mark {
  position: relative;
  width: 38px;
  height: 38px;
  display: grid;
  place-items: center;
  border: 1px solid rgba(53, 221, 203, 0.48);
  border-radius: 5px;
  color: var(--steward-teal);
  background: linear-gradient(145deg, rgba(53, 221, 203, 0.14), rgba(15, 159, 146, 0.035));
  font-family: var(--font-family-mono);
  font-size: 17px;
  font-weight: 700;
  overflow: hidden;
  box-shadow: inset 0 0 22px rgba(20, 184, 166, 0.1), 0 0 24px rgba(20, 184, 166, 0.07);
}

.brand-mark img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center 14%;
  transform: scale(1.03);
}

.brand-name {
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -0.035em;
}

.brand-sub,
.header-kicker,
.empty-kicker,
.artifact-kicker,
.approval-kicker {
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  letter-spacing: 0.18em;
  color: var(--steward-faint);
}

.icon-button {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border: 1px solid var(--steward-line);
  background: rgba(255, 255, 255, 0.025);
  color: var(--color-text-secondary);
  cursor: pointer;
  transition: 160ms ease;
}

.icon-button:hover {
  border-color: rgba(45, 212, 191, 0.45);
  color: var(--steward-teal);
  background: rgba(20, 184, 166, 0.08);
}

.search-box {
  height: 36px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 11px;
  border: 1px solid var(--steward-line);
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.028);
  color: var(--steward-faint);
  margin-bottom: 18px;
  transition: border-color 160ms ease, background 160ms ease;
}

.search-box:focus-within {
  border-color: var(--steward-line-strong);
  background: rgba(20, 184, 166, 0.04);
}

.search-box input {
  width: 100%;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--color-text-primary);
  font-size: 12px;
}

.search-box input::placeholder { color: var(--steward-faint); }

.session-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 4px 8px;
  font-family: var(--font-family-mono);
  font-size: 10px;
  letter-spacing: 0.12em;
  color: var(--steward-faint);
}

.session-count {
  color: var(--steward-teal);
  border: 1px solid rgba(53, 221, 203, 0.24);
  border-radius: 999px;
  padding: 1px 7px;
}

.session-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding-right: 2px;
}

.session-row {
  width: 100%;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 11px 10px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  text-align: left;
  cursor: pointer;
  color: var(--color-text-secondary);
  transition: background 150ms ease, border-color 150ms ease, color 150ms ease;
}

.session-row:hover {
  background: rgba(255, 255, 255, 0.035);
}

.session-row:focus-visible {
  outline: 1px solid rgba(53, 221, 203, 0.45);
  outline-offset: 1px;
}

.session-row.active {
  border-color: rgba(53, 221, 203, 0.28);
  background: linear-gradient(100deg, rgba(20, 184, 166, 0.14), rgba(20, 184, 166, 0.025));
  color: var(--color-text-primary);
  box-shadow: inset 2px 0 0 var(--steward-teal), 0 8px 26px rgba(0, 0, 0, 0.13);
}

.session-icon {
  width: 24px;
  height: 24px;
  flex: 0 0 24px;
  display: grid;
  place-items: center;
  color: var(--steward-faint);
}

.session-row.active .session-icon { color: var(--steward-teal); }

.session-copy {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  flex: 1;
}

.session-title {
  font-size: 12px;
  line-height: 1.35;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-time {
  font-family: var(--font-family-mono);
  font-size: 9px;
  color: var(--steward-faint);
}

.session-actions {
  display: flex;
  align-items: center;
  gap: 1px;
  flex: 0 0 auto;
  margin-top: 1px;
}

.session-delete {
  width: 26px;
  height: 26px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: var(--steward-faint);
  opacity: 0.5;
  cursor: pointer;
  transition: 150ms ease;
}

.session-row:hover .session-delete,
.session-row.active .session-delete,
.session-delete:focus-visible {
  opacity: 1;
}

.session-delete:hover:not(:disabled) {
  border-color: rgba(248, 113, 113, 0.3);
  background: rgba(127, 29, 29, 0.14);
  color: #fca5a5;
}

.session-delete:disabled {
  cursor: default;
  color: var(--steward-teal);
}

.session-arrow {
  opacity: 0;
  color: var(--steward-teal);
  margin-top: 5px;
  transition: 150ms ease;
}

.session-row:hover .session-arrow,
.session-row.active .session-arrow { opacity: 1; }

.session-empty {
  padding: 24px 8px;
  font-size: 12px;
  color: var(--steward-faint);
  text-align: center;
}

.sidebar-foot {
  padding-top: 15px;
  border-top: 1px solid var(--steward-line);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.persona-mini {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 64px;
  padding: 9px 10px;
  border: 1px solid rgba(53, 221, 203, 0.16);
  border-radius: 10px;
  background:
    radial-gradient(circle at 12% 18%, rgba(53, 221, 203, 0.13), transparent 42%),
    linear-gradient(145deg, rgba(255, 255, 255, 0.045), rgba(255, 255, 255, 0.012));
  overflow: hidden;
}

.persona-mini::after {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 1px;
  background: linear-gradient(180deg, transparent, rgba(53, 221, 203, 0.48), transparent);
}

.persona-avatar {
  width: 44px;
  height: 44px;
  flex: 0 0 44px;
  display: grid;
  place-items: center;
  border: 1px solid rgba(53, 221, 203, 0.32);
  border-radius: 50%;
  background: rgba(5, 12, 12, 0.68);
  color: var(--steward-teal);
  overflow: hidden;
  box-shadow: 0 0 20px rgba(20, 184, 166, 0.1), inset 0 0 14px rgba(20, 184, 166, 0.08);
}

.persona-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center 12%;
}

.persona-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 2px;
}

.persona-latin {
  color: var(--steward-teal);
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  letter-spacing: 0.14em;
  opacity: 0.72;
}

.persona-name {
  display: flex;
  align-items: baseline;
  gap: 6px;
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 600;
  letter-spacing: -0.01em;
}

.persona-name em {
  color: var(--steward-teal);
  font-family: var(--font-family-mono);
  font-size: 8px;
  font-style: normal;
  letter-spacing: 0.1em;
  opacity: 0.8;
}

.persona-role {
  color: var(--steward-faint);
  font-size: 9.5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.instance-card {
  position: relative;
  padding: 13px;
  border: 1px solid var(--steward-line);
  border-radius: 10px;
  background:
    linear-gradient(155deg, rgba(53, 221, 203, 0.055), rgba(255, 255, 255, 0.018));
  overflow: hidden;
}

.instance-card::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(53, 221, 203, 0.38), transparent);
}

.instance-head {
  display: flex;
  align-items: center;
  gap: 7px;
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  letter-spacing: 0.1em;
  color: var(--steward-faint);
}

.instance-code {
  margin-left: auto;
  max-width: 136px;
  color: var(--color-text-secondary);
  line-height: 1.45;
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.live-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--color-text-tertiary);
  box-shadow: 0 0 0 3px rgba(255, 255, 255, 0.03);
}

.live-dot.ok { background: var(--steward-teal); box-shadow: 0 0 0 3px rgba(53, 221, 203, 0.12), 0 0 10px rgba(53, 221, 203, 0.42); }
.live-dot.warn { background: var(--color-secondary-400); box-shadow: 0 0 0 3px rgba(251, 191, 36, 0.1); }
.live-dot.error { background: var(--color-error-400); }

.instance-row {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding-top: 9px;
  margin-top: 9px;
  border-top: 1px solid rgba(255, 255, 255, 0.045);
  font-size: 10.5px;
  color: var(--steward-muted);
}

.instance-path { max-width: 100px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.side-links {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.memory-link {
  flex: 1 1 100%;
  justify-content: flex-start;
  padding: 8px 10px;
  background: linear-gradient(90deg, rgba(20, 184, 166, 0.08), rgba(20, 184, 166, 0.015));
  color: rgba(200, 255, 248, 0.8);
  font-family: inherit;
  cursor: pointer;
}

.memory-link:hover { transform: none; }

.side-link {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 9px 4px;
  border: 1px solid var(--steward-line);
  border-radius: 7px;
  color: var(--steward-muted);
  font-size: 10.5px;
  text-decoration: none;
  transition: 150ms ease;
}

.side-link:hover {
  border-color: rgba(53, 221, 203, 0.34);
  color: var(--steward-teal);
  background: rgba(20, 184, 166, 0.06);
  transform: translateY(-1px);
}

.steward-main {
  position: relative;
  z-index: 1;
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  height: 100%;
}

.steward-header {
  height: 84px;
  flex: 0 0 84px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 0 clamp(22px, 4vw, 58px);
  border-bottom: 1px solid var(--steward-line);
  background: linear-gradient(180deg, rgba(10, 15, 15, 0.78), rgba(9, 13, 13, 0.56));
  backdrop-filter: blur(20px);
}

.header-title h1 {
  margin: 4px 0 0;
  font-size: clamp(19px, 2.1vw, 25px);
  line-height: 1.18;
  font-weight: 620;
  letter-spacing: -0.04em;
  max-width: 52vw;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
}

.background-banner {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 0 clamp(22px, 4vw, 58px);
  padding: 9px 12px;
  border: 1px solid rgba(53, 221, 203, 0.2);
  border-top: 0;
  border-radius: 0 0 10px 10px;
  background: rgba(20, 184, 166, 0.055);
  color: var(--steward-muted);
  font-size: 10.5px;
}

.background-banner strong {
  flex: 0 0 auto;
  color: var(--color-text-primary);
  font-size: 10.5px;
  font-weight: 560;
}

.background-banner > svg {
  flex: 0 0 auto;
  color: var(--steward-teal);
}

.background-banner.error {
  border-color: rgba(248, 113, 113, 0.28);
  background: rgba(127, 29, 29, 0.12);
}

.background-banner.error > svg {
  color: #f87171;
}

.background-hint {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--steward-faint);
}

.background-meta {
  flex: 0 0 auto;
  font-family: var(--font-family-mono);
  font-size: 9px;
  color: var(--steward-faint);
}

.background-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: 0 0 auto;
  height: 25px;
  padding: 0 8px;
  border: 1px solid rgba(53, 221, 203, 0.28);
  border-radius: 6px;
  background: rgba(20, 184, 166, 0.08);
  color: var(--steward-teal);
  font-size: 9.5px;
  cursor: pointer;
}

.background-action.danger {
  border-color: rgba(248, 113, 113, 0.26);
  color: #fca5a5;
  background: rgba(127, 29, 29, 0.1);
}

.health-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 30px;
  padding: 0 11px;
  border: 1px solid var(--steward-line);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.025);
  color: var(--steward-muted);
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  letter-spacing: 0.06em;
  white-space: nowrap;
}

.header-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 30px;
  padding: 0 11px;
  border: 1px solid var(--steward-line);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.018);
  color: var(--steward-muted);
  font-size: 10.5px;
  text-decoration: none;
  transition: 150ms ease;
  white-space: nowrap;
}

.header-link:hover {
  border-color: var(--steward-line-strong);
  color: var(--steward-teal);
  background: rgba(20, 184, 166, 0.06);
}

.permission-entry.direct {
  border-color: rgba(45, 212, 191, 0.42);
  color: #7ff5e7;
  background: rgba(20, 184, 166, 0.11);
}

.permission-entry.direct:hover {
  border-color: rgba(45, 212, 191, 0.65);
  color: #b8fff7;
}

.chat-stage {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 38px clamp(22px, 4vw, 58px) 8px;
  scroll-behavior: smooth;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.012), transparent 18rem);
}

.empty-state {
  max-width: 1000px;
  margin: max(4vh, 22px) auto 0;
  text-align: left;
  animation: rise-in 500ms ease-out both;
}

.empty-stage {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  gap: 26px;
  align-items: center;
}

.empty-copy { min-width: 0; }

.empty-orb {
  position: relative;
  width: 112px;
  height: 112px;
  margin: 0 0 26px;
  display: grid;
  place-items: center;
}

.orb-ring {
  position: absolute;
  border: 1px solid rgba(53, 221, 203, 0.24);
  border-radius: 50%;
  animation: orbit 12s linear infinite;
}

.ring-a { inset: 0; }
.ring-b { inset: 15px; border-color: rgba(53, 221, 203, 0.13); animation-direction: reverse; animation-duration: 9s; }

.orb-ring::after {
  content: '';
  position: absolute;
  width: 3px;
  height: 3px;
  top: -2px;
  left: 50%;
  border-radius: 50%;
  background: var(--steward-teal);
  box-shadow: 0 0 10px var(--steward-teal);
}

.orb-core {
  position: relative;
  z-index: 1;
  width: 76px;
  height: 76px;
  display: grid;
  place-items: center;
  border: 1px solid rgba(53, 221, 203, 0.52);
  border-radius: 50%;
  background: radial-gradient(circle at 50% 12%, rgba(53, 221, 203, 0.16), rgba(6, 13, 13, 0.94) 68%);
  color: var(--steward-teal);
  font-family: var(--font-family-mono);
  font-size: 23px;
  font-weight: 700;
  overflow: hidden;
  box-shadow: inset 0 0 28px rgba(20, 184, 166, 0.14), 0 0 44px rgba(20, 184, 166, 0.13);
}

.orb-core img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center 12%;
  transform: scale(1.02);
}

.operator-bay {
  position: relative;
  display: flex;
  min-width: 0;
  flex-direction: column;
  justify-content: center;
  align-self: stretch;
}

.operator-figure {
  position: relative;
  height: 438px;
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.operator-figure::before {
  content: '';
  position: absolute;
  inset: 8% -8% 10%;
  border-radius: 50%;
  background:
    radial-gradient(ellipse at 50% 45%, rgba(53, 221, 203, 0.11), transparent 62%);
  pointer-events: none;
}

.operator-figure::after {
  content: '';
  position: absolute;
  left: 16%;
  right: 16%;
  bottom: 4px;
  height: 18px;
  border-radius: 50%;
  background: radial-gradient(ellipse, rgba(0, 0, 0, 0.55), transparent 72%);
  filter: blur(5px);
}

.operator-figure img {
  position: relative;
  z-index: 1;
  height: 100%;
  max-width: 100%;
  object-fit: contain;
  filter: drop-shadow(0 24px 34px rgba(0, 0, 0, 0.34));
}

.operator-plate {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-top: 6px;
  padding-top: 13px;
  border-top: 1px solid rgba(53, 221, 203, 0.16);
}

.operator-index {
  color: var(--steward-teal);
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  letter-spacing: 0.16em;
  opacity: 0.7;
}

.operator-plate strong {
  font-size: 19px;
  font-weight: 620;
  letter-spacing: -0.035em;
  color: #f3faf8;
}

.operator-role {
  color: var(--steward-faint);
  font-size: 10px;
  line-height: 1.5;
}

.operator-quote {
  margin-top: 5px;
  color: rgba(228, 241, 238, 0.5);
  font-size: 11px;
  font-style: italic;
  letter-spacing: 0.02em;
}

.empty-kicker { color: var(--steward-teal); letter-spacing: 0.22em; margin-bottom: 14px; }

.empty-state h2 {
  margin: 0;
  font-size: clamp(34px, 4.4vw, 52px);
  line-height: 1.08;
  font-weight: 620;
  letter-spacing: -0.055em;
  color: #f6faf9;
}

.empty-lede {
  max-width: 610px;
  margin: 17px 0 30px;
  font-size: 14px;
  line-height: 1.8;
  color: var(--steward-muted);
}

.quick-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 11px;
  max-width: none;
  margin: 0;
}

.quick-card {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 72px;
  padding: 14px 15px;
  border: 1px solid var(--steward-line);
  border-radius: 9px;
  background:
    linear-gradient(145deg, rgba(255, 255, 255, 0.038), rgba(255, 255, 255, 0.012));
  color: var(--color-text-primary);
  text-align: left;
  cursor: pointer;
  overflow: hidden;
  transition: transform 180ms ease, border-color 180ms ease, background 180ms ease, box-shadow 180ms ease;
}

.quick-card::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 2px;
  background: linear-gradient(180deg, transparent, rgba(53, 221, 203, 0.52), transparent);
  opacity: 0;
  transition: opacity 180ms ease;
}

.quick-card:hover:not(:disabled) {
  border-color: var(--steward-line-strong);
  background: linear-gradient(145deg, rgba(20, 184, 166, 0.1), rgba(255, 255, 255, 0.018));
  transform: translateY(-2px);
  box-shadow: 0 14px 34px rgba(0, 0, 0, 0.2);
}

.quick-card:hover:not(:disabled)::before { opacity: 1; }

.quick-card:disabled { opacity: 0.5; cursor: wait; }
.quick-icon { color: var(--steward-teal); flex: 0 0 auto; }
.quick-copy { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.quick-label { font-size: 14px; font-weight: 580; letter-spacing: -0.015em; }
.quick-hint { font-size: 10.5px; color: var(--steward-faint); }
.quick-arrow { margin-left: auto; color: var(--steward-faint); opacity: 0; transform: rotate(45deg); transition: 160ms ease; }
.quick-card:hover .quick-arrow { opacity: 1; color: var(--steward-teal); }

.capability-strip {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-start;
  gap: 8px;
  margin: 26px 0 0;
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  letter-spacing: 0.05em;
}

.capability-strip span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 9px;
  border: 1px solid rgba(255, 255, 255, 0.065);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.018);
}

.history-loading {
  padding: 80px 0;
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 8px;
  color: var(--steward-muted);
  font-size: 12px;
}

.message-list {
  max-width: 900px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 30px;
}

.message.user {
  display: flex;
  justify-content: flex-end;
  animation: rise-in 260ms ease-out both;
}

.user-bubble {
  max-width: min(660px, 84%);
  padding: 13px 17px;
  border: 1px solid rgba(53, 221, 203, 0.24);
  border-radius: 12px 12px 4px 12px;
  background:
    linear-gradient(145deg, rgba(20, 184, 166, 0.16), rgba(20, 184, 166, 0.055));
  color: #eefbf7;
  font-size: 13.5px;
  line-height: 1.68;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.17), inset 0 1px 0 rgba(255, 255, 255, 0.045);
}
.user-attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 9px;
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}
.user-attachment {
  max-width: 220px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  overflow: hidden;
  border: 1px solid rgba(53, 221, 203, 0.2);
  border-radius: 999px;
  background: rgba(5, 18, 17, 0.24);
  color: rgba(228, 241, 238, 0.72);
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  line-height: 1.4;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.user-attachment svg { flex: 0 0 auto; opacity: 0.72; }

.message.assistant { animation: rise-in 300ms ease-out both; }

.message-head {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 0 0 9px 7px;
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  letter-spacing: 0.12em;
}

.assistant-avatar {
  width: 29px;
  height: 29px;
  display: grid;
  place-items: center;
  border: 1px solid rgba(53, 221, 203, 0.4);
  border-radius: 50%;
  color: var(--steward-teal);
  background: linear-gradient(145deg, rgba(53, 221, 203, 0.14), rgba(20, 184, 166, 0.035));
  font-size: 11px;
  overflow: hidden;
  box-shadow: inset 0 0 14px rgba(20, 184, 166, 0.08);
}

.assistant-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center 12%;
}

.assistant-name { color: var(--steward-teal); letter-spacing: 0.16em; }
.message-time { margin-left: 2px; color: var(--steward-faint); }

.assistant-body {
  position: relative;
  max-width: 100%;
  padding: 20px 22px 18px;
  border: 1px solid var(--steward-line);
  border-radius: 12px;
  background:
    linear-gradient(160deg, rgba(255, 255, 255, 0.042), rgba(255, 255, 255, 0.012) 62%);
  box-shadow: 0 18px 48px rgba(0, 0, 0, 0.16);
  overflow: hidden;
}

.assistant-body::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(53, 221, 203, 0.3), transparent);
  pointer-events: none;
}

.tool-trace {
  margin-bottom: 17px;
}

.tool-trace details {
  padding: 0;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.062);
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.13);
}

.tool-trace summary {
  display: flex;
  align-items: center;
  gap: 7px;
  min-height: 34px;
  padding: 7px 10px;
  list-style: none;
  cursor: pointer;
  color: var(--steward-muted);
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  letter-spacing: 0.05em;
  user-select: none;
  transition: background 150ms ease, color 150ms ease;
}

.tool-trace summary:hover {
  background: rgba(20, 184, 166, 0.055);
  color: var(--color-text-secondary);
}

.tool-trace summary::-webkit-details-marker { display: none; }
.trace-count {
  padding: 1px 5px;
  border: 1px solid rgba(53, 221, 203, 0.2);
  border-radius: 999px;
  color: var(--steward-teal);
  font-size: 8.5px;
}
.trace-toggle { margin-left: auto; color: var(--steward-faint); }
.trace-chevron {
  color: var(--steward-faint);
  transition: transform 180ms ease;
}
.tool-trace details[open] .trace-toggle { opacity: 0; }
.tool-trace details[open] .trace-chevron { transform: rotate(180deg); }

.trace-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 9px 11px 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.055);
  background: rgba(0, 0, 0, 0.09);
}

.trace-row {
  display: flex;
  align-items: baseline;
  gap: 7px;
  min-height: 19px;
  font-size: 10.5px;
  color: var(--steward-muted);
}

.trace-state { display: inline-flex; flex: 0 0 auto; position: relative; top: 2px; }
.trace-state.done { color: var(--steward-teal); }
.trace-state.error { color: var(--color-error-400); }
.trace-state.running { color: var(--color-secondary-400); }
.trace-label { color: var(--color-text-secondary); flex: 0 0 auto; }
.trace-arg { color: var(--steward-faint); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.trace-preview { color: var(--steward-faint); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.trace-error { color: var(--color-error-300); }

.assistant-markdown {
  font-size: 14px;
  line-height: 1.85;
  color: #e2ece9;
  overflow-wrap: anywhere;
}

.assistant-markdown :deep(p) { margin: 0 0 12px; }
.assistant-markdown :deep(p:last-child) { margin-bottom: 0; }
.assistant-markdown :deep(strong) { color: #ffffff; font-weight: 620; }
.assistant-markdown :deep(em) { color: #c7d8d4; }

.assistant-markdown :deep(h1),
.assistant-markdown :deep(h2),
.assistant-markdown :deep(h3),
.assistant-markdown :deep(h4) {
  margin: 22px 0 10px;
  color: #f7fbfa;
  font-weight: 620;
  letter-spacing: -0.03em;
  line-height: 1.35;
}

.assistant-markdown :deep(h1) {
  padding-bottom: 9px;
  border-bottom: 1px solid rgba(53, 221, 203, 0.14);
  font-size: 22px;
}
.assistant-markdown :deep(h2) { font-size: 18.5px; }
.assistant-markdown :deep(h3) { font-size: 16px; }
.assistant-markdown :deep(h4) { font-size: 14.5px; }
.assistant-markdown :deep(h1:first-child),
.assistant-markdown :deep(h2:first-child),
.assistant-markdown :deep(h3:first-child) { margin-top: 0; }

.assistant-markdown :deep(ul),
.assistant-markdown :deep(ol) { margin: 8px 0 14px; padding-left: 20px; }
.assistant-markdown :deep(ul) { list-style: disc outside; }
.assistant-markdown :deep(ol) { list-style: decimal outside; }
.assistant-markdown :deep(li) { margin: 5px 0; display: list-item; }
.assistant-markdown :deep(li)::marker { color: var(--steward-teal); }
.assistant-markdown :deep(li > p) { margin-bottom: 5px; }

.assistant-markdown :deep(code) {
  padding: 1px 5px;
  border: 1px solid rgba(53, 221, 203, 0.12);
  border-radius: 3px;
  background: rgba(20, 184, 166, 0.075);
  color: #b8f4e9;
  font-family: var(--font-family-mono);
  font-size: 0.86em;
}

.assistant-markdown :deep(.md-code-wrap) {
  margin: 13px 0 16px;
  border: 1px solid rgba(53, 221, 203, 0.16);
  border-radius: 9px;
  background: #081011;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.22);
  overflow: hidden;
}

.assistant-markdown :deep(.md-code-head) {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 34px;
  padding: 6px 9px 6px 13px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.075);
  background: linear-gradient(180deg, rgba(53, 221, 203, 0.065), rgba(255, 255, 255, 0.018));
}

.assistant-markdown :deep(.md-code-lang) {
  color: #7ee6d7;
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.16em;
}

.assistant-markdown :deep(.md-copy) {
  padding: 4px 9px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  border-radius: 4px;
  background: transparent;
  color: rgba(223, 245, 241, 0.52);
  font: 9px/1.2 var(--font-family-mono);
  cursor: pointer;
  transition: color 150ms ease, border-color 150ms ease, background 150ms ease;
}

.assistant-markdown :deep(.md-copy:hover) {
  color: #e9fffb;
  border-color: rgba(53, 221, 203, 0.38);
  background: rgba(53, 221, 203, 0.08);
}

.assistant-markdown :deep(.md-copy.copied) {
  color: var(--steward-teal);
  border-color: rgba(53, 221, 203, 0.42);
}

.assistant-markdown :deep(pre) {
  margin: 0;
  padding: 14px 15px 16px;
  border: 0;
  background: transparent;
  overflow-x: auto;
  font-family: var(--font-family-mono);
  font-size: 11.5px;
  line-height: 1.72;
  tab-size: 2;
}

.assistant-markdown :deep(pre code) {
  padding: 0;
  border: 0;
  background: transparent;
  color: #d9e8e4;
  font-size: inherit;
}

.assistant-markdown :deep(.tok-kw) { color: #70e6d4; }
.assistant-markdown :deep(.tok-str) { color: #b8d99b; }
.assistant-markdown :deep(.tok-com) { color: #6f8480; font-style: italic; }
.assistant-markdown :deep(.tok-num) { color: #f2c879; }
.assistant-markdown :deep(.tok-fn) { color: #94c5f2; }
.assistant-markdown :deep(.tok-attr) { color: #f1d79a; }
.assistant-markdown :deep(.tok-punc) { color: #a7bab6; }

.assistant-markdown :deep(.md-table-wrap) {
  margin: 12px 0 16px;
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.018);
  overflow-x: auto;
}

.assistant-markdown :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 0;
  font-size: 11.5px;
  line-height: 1.58;
}

.assistant-markdown :deep(th),
.assistant-markdown :deep(td) {
  padding: 8px 11px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.055);
  text-align: left;
  vertical-align: top;
}

.assistant-markdown :deep(th) {
  border-bottom-color: rgba(53, 221, 203, 0.14);
  background: rgba(53, 221, 203, 0.07);
  color: #9af0e3;
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  font-weight: 500;
  letter-spacing: 0.055em;
  white-space: nowrap;
}

.assistant-markdown :deep(tbody tr:last-child td) { border-bottom: 0; }
.assistant-markdown :deep(tbody tr:nth-child(even)) { background: rgba(255, 255, 255, 0.015); }

.assistant-markdown :deep(blockquote) {
  margin: 13px 0 16px;
  padding: 11px 15px;
  border-left: 2px solid rgba(53, 221, 203, 0.55);
  border-radius: 0 8px 8px 0;
  background: linear-gradient(90deg, rgba(53, 221, 203, 0.07), rgba(255, 255, 255, 0.012));
  color: #b9ccc8;
}

.assistant-markdown :deep(hr) {
  margin: 22px 0;
  border: 0;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
}

.assistant-markdown :deep(a) {
  color: var(--steward-teal);
  text-decoration: underline;
  text-decoration-thickness: 1px;
  text-underline-offset: 3px;
}

.assistant-markdown :deep(.md-img) {
  display: block;
  max-width: 100%;
  max-height: 460px;
  margin: 12px 0;
  border: 1px solid var(--steward-line);
  border-radius: 8px;
  object-fit: contain;
  background: rgba(0, 0, 0, 0.2);
}

.assistant-markdown :deep(del) { color: var(--steward-faint); }

.thinking-row {
  display: flex;
  align-items: center;
  gap: 9px;
  min-height: 28px;
  color: var(--steward-muted);
  font-family: var(--font-family-mono);
  font-size: 10px;
  letter-spacing: 0.04em;
}

.thinking-dots { display: inline-flex; gap: 3px; }
.thinking-dots i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--steward-teal);
  animation: dot-pulse 1.1s infinite;
}
.thinking-dots i:nth-child(2) { animation-delay: 0.16s; }
.thinking-dots i:nth-child(3) { animation-delay: 0.32s; }

.artifact-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
  gap: 12px;
  margin-top: 20px;
}

.artifact-card {
  position: relative;
  border: 1px solid var(--steward-line);
  border-radius: 10px;
  background:
    linear-gradient(155deg, rgba(53, 221, 203, 0.045), rgba(255, 255, 255, 0.014) 62%);
  overflow: hidden;
  transition: transform 180ms ease, border-color 180ms ease;
}

.artifact-card:hover {
  border-color: rgba(53, 221, 203, 0.22);
  transform: translateY(-2px);
}

.artifact-card::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(53, 221, 203, 0.35), transparent);
}

.artifact-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 14px 14px 11px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}

.artifact-icon {
  width: 29px;
  height: 29px;
  display: grid;
  place-items: center;
  flex: 0 0 29px;
  border: 1px solid rgba(53, 221, 203, 0.2);
  border-radius: 7px;
  color: var(--steward-teal);
  background: rgba(20, 184, 166, 0.075);
}

.artifact-head h3 {
  margin: 3px 0 0;
  font-size: 14px;
  line-height: 1.32;
  font-weight: 580;
  letter-spacing: -0.02em;
}

.artifact-summary {
  margin-left: auto;
  max-width: 45%;
  text-align: right;
  font-family: var(--font-family-mono);
  font-size: 9px;
  line-height: 1.5;
  color: var(--steward-faint);
}

.artifact-body { padding: 12px 14px 13px; }
.artifact-foot {
  display: flex;
  justify-content: space-between;
  padding: 8px 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.04);
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  letter-spacing: 0.08em;
}

.check-row {
  display: grid;
  grid-template-columns: 8px 96px minmax(0, 1fr);
  gap: 8px;
  align-items: baseline;
  padding: 5px 0;
  font-size: 11px;
}
.check-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--steward-teal); box-shadow: 0 0 8px rgba(53, 221, 203, 0.35); }
.check-dot.warn { background: var(--color-secondary-400); }
.check-dot.error { background: var(--color-error-400); }
.check-name { color: var(--color-text-secondary); }
.check-detail { color: var(--steward-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.metric-row {
  display: flex;
  gap: 26px;
  padding: 4px 0 10px;
}
.metric-row div { display: flex; flex-direction: column; gap: 2px; }
.metric-row strong { font-family: var(--font-family-mono); font-size: 24px; line-height: 1.1; font-weight: 500; color: var(--steward-teal); letter-spacing: -0.03em; }
.metric-row span { font-size: 9.5px; color: var(--steward-faint); }

.chip-cloud { display: flex; flex-wrap: wrap; gap: 5px; }
.data-chip {
  display: inline-flex;
  gap: 5px;
  padding: 3px 8px;
  border: 1px solid var(--steward-line);
  border-radius: 999px;
  color: var(--steward-muted);
  font-family: var(--font-family-mono);
  font-size: 9px;
}
.data-chip b { color: var(--steward-teal); font-weight: 500; }

.search-result {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 0;
  border-bottom: 1px solid rgba(255, 255, 255, 0.045);
  font-size: 11px;
}
.search-result:last-child { border-bottom: 0; }
.search-result a { color: var(--steward-teal); text-decoration: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.search-result a:hover { text-decoration: underline; }
.search-result .mono { color: var(--steward-faint); flex: 0 0 auto; }

.warning-block {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 6px 0;
  padding: 7px 8px;
  border-left: 2px solid rgba(239, 68, 68, 0.55);
  background: rgba(239, 68, 68, 0.045);
  color: var(--color-error-300);
  font-size: 10px;
  line-height: 1.55;
}
.warning-block.amber { border-left-color: rgba(251, 191, 36, 0.55); background: rgba(251, 191, 36, 0.045); color: var(--color-secondary-300); }
.warning-label { font-family: var(--font-family-mono); font-size: 9px; opacity: 0.75; }
.muted { margin: 4px 0 0; color: var(--steward-faint); font-size: 10px; line-height: 1.6; }

.logs-body pre {
  max-height: 150px;
  overflow: auto;
  margin: 0;
  padding: 8px;
  background: rgba(0, 0, 0, 0.22);
  color: var(--steward-muted);
  font-family: var(--font-family-mono);
  font-size: 9px;
  line-height: 1.55;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.message-error {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 12px;
  padding: 8px 10px;
  border-left: 2px solid rgba(239, 68, 68, 0.5);
  background: rgba(239, 68, 68, 0.05);
  color: var(--color-error-300);
  font-size: 11px;
  line-height: 1.6;
}

.approval-section,
.job-section {
  max-width: 900px;
  margin: 30px auto 0;
  animation: rise-in 280ms ease-out both;
}

.section-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  color: var(--steward-muted);
  font-family: var(--font-family-mono);
  font-size: 10.5px;
  letter-spacing: 0.08em;
}
.section-badge {
  margin-left: 2px;
  padding: 2px 7px;
  border: 1px solid rgba(53, 221, 203, 0.3);
  border-radius: 999px;
  color: var(--steward-teal);
  font-size: 9px;
}

.approval-clear {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-left: auto;
  padding: 3px 7px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 5px;
  background: transparent;
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.04em;
  cursor: pointer;
  transition: border-color 160ms ease, color 160ms ease, background 160ms ease;
}

.approval-clear:hover {
  border-color: rgba(53, 221, 203, 0.3);
  background: rgba(53, 221, 203, 0.06);
  color: var(--steward-teal);
}

.approval-card {
  position: relative;
  padding: 16px 17px 15px;
  border: 1px solid rgba(243, 201, 105, 0.24);
  border-left: 3px solid rgba(243, 201, 105, 0.58);
  border-radius: 10px;
  background: linear-gradient(150deg, rgba(243, 201, 105, 0.055), rgba(255, 255, 255, 0.014));
  box-shadow: 0 14px 38px rgba(0, 0, 0, 0.13);
}
.approval-card + .approval-card { margin-top: 9px; }
.approval-card.executed { border-color: rgba(53, 221, 203, 0.24); border-left-color: rgba(53, 221, 203, 0.64); background: linear-gradient(150deg, rgba(20, 184, 166, 0.07), rgba(255, 255, 255, 0.012)); }
.approval-card.rejected,
.approval-card.failed,
.approval-card.expired { opacity: 0.78; }

.approval-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.approval-icon {
  width: 30px;
  height: 30px;
  display: grid;
  place-items: center;
  flex: 0 0 30px;
  border: 1px solid rgba(243, 201, 105, 0.25);
  border-radius: 7px;
  color: var(--steward-amber);
  background: rgba(243, 201, 105, 0.055);
}
.approval-card.executed .approval-icon { border-color: rgba(53, 221, 203, 0.25); color: var(--steward-teal); background: rgba(53, 221, 203, 0.055); }
.approval-head h3 { margin: 4px 0 0; font-size: 14px; line-height: 1.4; font-weight: 580; }
.approval-status {
  margin-left: auto;
  flex: 0 0 auto;
  padding: 3px 8px;
  border: 1px solid rgba(243, 201, 105, 0.25);
  border-radius: 999px;
  color: var(--steward-amber);
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.05em;
}
.approval-card.executed .approval-status { color: var(--steward-teal); border-color: rgba(53, 221, 203, 0.28); }

.approval-details {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 8px 18px;
  margin: 13px 0;
  padding: 11px 0;
  border-top: 1px solid rgba(255, 255, 255, 0.055);
  border-bottom: 1px solid rgba(255, 255, 255, 0.055);
}
.approval-detail { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.approval-detail span { font-family: var(--font-family-mono); font-size: 8.5px; letter-spacing: 0.06em; color: var(--steward-faint); }
.approval-detail strong { font-size: 10.5px; font-weight: 450; color: var(--steward-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.approval-file-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  max-height: 170px;
  margin: -2px 0 12px;
  padding: 8px 10px;
  overflow: auto;
  border: 1px solid rgba(243, 201, 105, 0.16);
  border-radius: 5px;
  background: rgba(0, 0, 0, 0.18);
}
.approval-file-row {
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  line-height: 1.5;
  color: var(--steward-muted);
  overflow-wrap: anywhere;
}

.approval-actions { display: flex; justify-content: flex-end; gap: 8px; }
.btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 8px 14px;
  border: 1px solid var(--steward-line);
  border-radius: 6px;
  background: transparent;
  color: var(--steward-muted);
  font-size: 10.5px;
  cursor: pointer;
  transition: 150ms ease;
}
.btn:hover:not(:disabled) { border-color: rgba(255, 255, 255, 0.2); color: var(--color-text-primary); }
.btn.approve { border-color: rgba(53, 221, 203, 0.35); background: rgba(20, 184, 166, 0.1); color: var(--steward-teal); }
.btn.approve:hover:not(:disabled) { background: rgba(20, 184, 166, 0.17); box-shadow: 0 0 18px rgba(20, 184, 166, 0.09); }
.btn:disabled { opacity: 0.55; cursor: wait; }
.approval-error,
.approval-result {
  display: flex;
  align-items: center;
  gap: 6px;
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  color: var(--steward-faint);
}
.approval-error { color: var(--color-error-300); }

.job-card {
  padding: 12px 14px;
  border: 1px solid var(--steward-line);
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.025);
}
.job-card + .job-card { margin-top: 7px; }
.job-top { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.job-name { font-size: 11.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.job-status { flex: 0 0 auto; font-family: var(--font-family-mono); font-size: 9px; color: var(--steward-muted); }
.job-status.completed { color: var(--steward-teal); }
.job-status.failed { color: var(--color-error-400); }
.job-status.running { color: var(--color-secondary-400); }
.job-progress { height: 4px; margin: 9px 0 7px; border-radius: 999px; background: rgba(255, 255, 255, 0.06); overflow: hidden; }
.job-progress span { display: block; height: 100%; border-radius: 999px; background: linear-gradient(90deg, var(--steward-teal-deep), var(--steward-teal)); transition: width 400ms ease; }
.job-meta { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 10px; font-family: var(--font-family-mono); font-size: 8.5px; color: var(--steward-faint); }
.job-meta .mono { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 60%; }
.job-error { color: var(--color-error-300); }

.chat-bottom-spacer { height: 24px; }

.composer-area {
  flex: 0 0 auto;
  padding: 12px clamp(22px, 4vw, 58px) 14px;
  background: linear-gradient(180deg, rgba(9, 12, 12, 0), rgba(9, 12, 12, 0.92) 30%);
}

.composer-pending {
  max-width: 1040px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin: 0 auto 8px;
}
.composer-queue {
  max-width: 1040px;
  margin: 0 auto 8px;
  padding: 8px 10px;
  border: 1px solid rgba(53, 221, 203, 0.18);
  border-radius: 10px;
  background: linear-gradient(150deg, rgba(20, 184, 166, 0.06), rgba(255, 255, 255, 0.012));
}
.composer-queue-head {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--steward-muted);
  font-size: 10.5px;
}
.composer-queue-head strong { color: var(--steward-teal); font-weight: 620; }
.composer-queue-head span { color: var(--steward-faint); }
.queue-pulse {
  width: 6px;
  height: 6px;
  flex: 0 0 6px;
  border-radius: 50%;
  background: var(--steward-teal);
  box-shadow: 0 0 0 3px rgba(53, 221, 203, 0.1);
}
.queue-clear {
  margin-left: auto;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--steward-faint);
  font-size: 10px;
  cursor: pointer;
}
.queue-clear:hover { color: var(--steward-teal); }
.queue-clear:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.queue-pulse.interrupting {
  background: #fbbf24;
  box-shadow: 0 0 0 3px rgba(251, 191, 36, 0.12);
  animation: queue-interrupt-pulse 900ms ease-in-out infinite;
}
@keyframes queue-interrupt-pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.45; transform: scale(0.72); }
}
.queue-send {
  flex: 0 0 auto;
  height: 23px;
  padding: 0 8px;
  border: 1px solid rgba(53, 221, 203, 0.3);
  border-radius: 6px;
  background: rgba(20, 184, 166, 0.1);
  color: var(--steward-teal);
  font-size: 10px;
  cursor: pointer;
}
.queue-send:hover { background: rgba(20, 184, 166, 0.18); }
.queue-send:disabled {
  opacity: 0.55;
  cursor: wait;
}
.composer-queue-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin-top: 7px;
  max-height: 136px;
  overflow-y: auto;
}
.queue-item {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  padding: 6px 8px;
  border: 1px solid rgba(228, 241, 238, 0.07);
  border-radius: 9px;
  background: linear-gradient(150deg, rgba(255, 255, 255, 0.045), rgba(255, 255, 255, 0.012));
  color: var(--steward-faint);
  font-size: 10.5px;
  transition: border-color 160ms ease, background 160ms ease, opacity 160ms ease;
}
.queue-item.editing {
  border-color: rgba(53, 221, 203, 0.3);
  background: rgba(20, 184, 166, 0.055);
}
.queue-item.sending { opacity: 0.68; }
.queue-item > svg { flex: 0 0 auto; color: rgba(53, 221, 203, 0.48); }
.queue-item-text {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  color: var(--steward-muted);
  white-space: nowrap;
  text-overflow: ellipsis;
  cursor: text;
}
.queue-item em { flex: 0 0 auto; color: var(--steward-faint); font-size: 9px; font-style: normal; }
.queue-item-actions {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 2px;
  margin-left: auto;
  opacity: 0.82;
}
.queue-action {
  display: grid;
  place-items: center;
  width: 23px;
  height: 23px;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--steward-faint);
  cursor: pointer;
  transition: color 140ms ease, background 140ms ease;
}
.queue-action:hover { color: var(--steward-teal); background: rgba(53, 221, 203, 0.08); }
.queue-action:disabled { opacity: 0.4; cursor: not-allowed; }
.queue-action.danger:hover { color: #fca5a5; background: rgba(248, 113, 113, 0.08); }
.queue-action.send-now { color: rgba(53, 221, 203, 0.88); }
.queue-action.send-now:hover { background: rgba(20, 184, 166, 0.16); }
.queue-edit-input {
  flex: 1 1 auto;
  min-width: 0;
  height: 24px;
  padding: 0 4px;
  border: 0;
  border-bottom: 1px solid rgba(53, 221, 203, 0.35);
  background: transparent;
  color: #e4f1ee;
  font: inherit;
  outline: none;
}
.composer-pending-file {
  min-width: 0;
  max-width: 280px;
  height: 38px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 6px 4px 5px;
  border: 1px solid rgba(53, 221, 203, 0.2);
  border-radius: 10px;
  background: linear-gradient(150deg, rgba(20, 184, 166, 0.075), rgba(255, 255, 255, 0.015));
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.16);
}
.pending-thumb,
.pending-file-icon {
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 7px;
}
.pending-thumb { display: block; object-fit: cover; background: #0d1413; }
.pending-thumb-action { cursor: pointer; transition: transform 140ms ease, border-color 140ms ease; }
.pending-thumb-action:hover { border-color: rgba(53, 221, 203, 0.55); transform: translateY(-1px); }
.pending-file-icon.image { cursor: pointer; }
.pending-file-icon.image:hover { border-color: rgba(53, 221, 203, 0.45); }
.pending-file-icon {
  display: grid;
  place-items: center;
  color: var(--steward-teal);
  background: rgba(20, 184, 166, 0.075);
}
.pending-file-icon.doc { color: var(--steward-amber); background: rgba(243, 201, 105, 0.06); }
.pending-copy { min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.pending-name {
  max-width: 190px;
  overflow: hidden;
  color: var(--steward-muted);
  font-size: 10.5px;
  line-height: 1.25;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.pending-kind {
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 8px;
  line-height: 1.2;
  letter-spacing: 0.08em;
}
.pending-remove {
  width: 22px;
  height: 22px;
  flex: 0 0 22px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--steward-faint);
  cursor: pointer;
  transition: 140ms ease;
}
.pending-remove:hover:not(:disabled) { background: rgba(248, 113, 113, 0.09); color: #fca5a5; }
.pending-remove:disabled { opacity: 0.4; cursor: default; }
.pending-uploading {
  height: 38px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 0 11px;
  border: 1px dashed rgba(53, 221, 203, 0.26);
  border-radius: 10px;
  color: var(--steward-teal);
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.03em;
}

.composer-box {
  position: relative;
  max-width: 1040px;
  margin: 0 auto;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 14px;
  background:
    radial-gradient(circle at 8% 0%, rgba(53, 221, 203, 0.045), transparent 24rem),
    linear-gradient(160deg, rgba(21, 29, 28, 0.96), rgba(10, 14, 14, 0.97));
  box-shadow:
    0 26px 70px -26px rgba(0, 0, 0, 0.72),
    inset 0 1px 0 rgba(255, 255, 255, 0.035);
  transition: border-color 160ms ease, box-shadow 160ms ease;
  overflow: visible;
}
.composer-box::before {
  content: '';
  position: absolute;
  top: 0;
  left: 11%;
  right: 11%;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(53, 221, 203, 0.26), transparent);
  pointer-events: none;
}
.composer-box:focus-within {
  border-color: rgba(53, 221, 203, 0.42);
  box-shadow:
    0 0 0 3px rgba(20, 184, 166, 0.06),
    0 26px 78px -26px rgba(0, 0, 0, 0.8);
}
.composer-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 38px;
  padding: 2px 10px 10px 12px;
}
.composer-tools {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
}
.composer-upload {
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 1px solid var(--steward-line);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.018);
  color: var(--steward-faint);
  cursor: pointer;
  transition: 150ms ease;
}
.composer-upload:hover:not(:disabled) {
  border-color: rgba(53, 221, 203, 0.34);
  background: rgba(20, 184, 166, 0.07);
  color: var(--steward-teal);
}
.composer-upload:disabled { opacity: 0.48; cursor: wait; }
.composer-upload:focus-visible,
.pending-remove:focus-visible { outline: 1px solid rgba(53, 221, 203, 0.6); outline-offset: 2px; }
.composer-divider {
  width: 1px;
  height: 14px;
  flex: 0 0 1px;
  margin: 0 3px;
  background: var(--steward-line);
}
.composer-tool {
  height: 28px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 0 9px;
  border: 1px solid var(--steward-line);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.018);
  color: var(--steward-faint);
  font-size: 10.5px;
  cursor: pointer;
  transition: 150ms ease;
}
.composer-tool svg { flex: 0 0 auto; }
.composer-tool span { white-space: nowrap; }
.composer-tool em {
  color: var(--steward-teal);
  font-family: var(--font-family-mono);
  font-size: 8px;
  font-style: normal;
  opacity: 0.7;
}
.composer-tool:hover {
  border-color: rgba(53, 221, 203, 0.28);
  background: rgba(20, 184, 166, 0.06);
  color: var(--steward-muted);
}
.composer-actions { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }
.composer-hint {
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  color: var(--steward-faint);
  opacity: 0.82;
  white-space: nowrap;
}
.stop-button {
  height: 34px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 0 11px;
  border: 1px solid rgba(248, 113, 113, 0.28);
  border-radius: 8px;
  background: rgba(248, 113, 113, 0.045);
  color: #fca5a5;
  font-size: 10.5px;
  cursor: pointer;
  transition: 150ms ease;
}
.stop-button:hover { color: #fecaca; border-color: rgba(248, 113, 113, 0.5); background: rgba(248, 113, 113, 0.08); }
.send-button {
  height: 34px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 0 13px;
  border: 1px solid rgba(53, 221, 203, 0.6);
  border-radius: 8px;
  background: linear-gradient(135deg, #45e5d2, #16b8a5);
  color: #061313;
  font-size: 11.5px;
  font-weight: 620;
  letter-spacing: 0.01em;
  cursor: pointer;
  transition: 150ms ease;
  box-shadow:
    0 10px 26px -14px rgba(22, 184, 165, 0.65),
    0 1px 0 rgba(255, 255, 255, 0.28) inset;
}
.send-button:hover:not(:disabled) {
  filter: brightness(1.06);
  transform: translateY(-1px);
  box-shadow:
    0 14px 30px -14px rgba(22, 184, 165, 0.75),
    0 1px 0 rgba(255, 255, 255, 0.32) inset;
}
.send-button:disabled { opacity: 0.3; cursor: default; box-shadow: none; }
.send-button.queue {
  border-color: rgba(53, 221, 203, 0.32);
  background: rgba(20, 184, 166, 0.1);
  color: var(--steward-teal);
  box-shadow: none;
}
.send-button.queue:hover:not(:disabled) {
  background: rgba(20, 184, 166, 0.16);
  box-shadow: none;
}

.composer-foot {
  max-width: 1040px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin: 8px auto 0;
}
.composer-note {
  flex: 1;
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  letter-spacing: 0.035em;
  line-height: 1.5;
}
.composer-signature {
  flex: 0 0 auto;
  color: rgba(53, 221, 203, 0.42);
  font-family: var(--font-family-mono);
  font-size: 7.5px;
  letter-spacing: 0.16em;
  white-space: nowrap;
}

.composer-error {
  max-width: 900px;
  margin: 0 auto 7px;
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--color-error-300);
  font-size: 10.5px;
}

.spin { animation: spin 0.9s linear infinite; }

.chat-stage::-webkit-scrollbar,
.session-list::-webkit-scrollbar,
.assistant-markdown :deep(pre)::-webkit-scrollbar,
.assistant-markdown :deep(.md-table-wrap)::-webkit-scrollbar { width: 8px; height: 8px; }
.chat-stage::-webkit-scrollbar-track,
.session-list::-webkit-scrollbar-track,
.assistant-markdown :deep(pre)::-webkit-scrollbar-track,
.assistant-markdown :deep(.md-table-wrap)::-webkit-scrollbar-track { background: transparent; }
.chat-stage::-webkit-scrollbar-thumb,
.session-list::-webkit-scrollbar-thumb,
.assistant-markdown :deep(pre)::-webkit-scrollbar-thumb,
.assistant-markdown :deep(.md-table-wrap)::-webkit-scrollbar-thumb {
  border: 2px solid transparent;
  border-radius: 999px;
  background: rgba(53, 221, 203, 0.18);
  background-clip: padding-box;
}

.chat-stage, .session-list { scrollbar-width: thin; scrollbar-color: rgba(53, 221, 203, 0.18) transparent; }

/* ── 技能 / 插件管理舱 ── */

.loadout-entry {
  border-color: rgba(53, 221, 203, 0.3);
  background: rgba(20, 184, 166, 0.055);
  color: var(--steward-teal);
}

@keyframes loadout-pop {
  from { transform: translateY(8px) scale(0.985); opacity: 0; }
  to { transform: translateY(0) scale(1); opacity: 1; }
}

.loadout-pop-enter-active,
.loadout-pop-leave-active {
  transition: opacity 180ms ease, transform 180ms ease;
}
.loadout-pop-enter-from,
.loadout-pop-leave-to {
  opacity: 0;
  transform: translateY(8px) scale(0.985);
}

.loadout-float {
  position: absolute;
  left: 0;
  bottom: calc(100% + 10px);
  z-index: 80;
  display: flex;
  flex-direction: column;
  width: min(560px, calc(100vw - 24px));
  max-height: min(64vh, 540px);
  overflow: hidden;
  border: 1px solid rgba(53, 221, 203, 0.26);
  border-radius: 14px;
  background:
    radial-gradient(circle at 100% 0%, rgba(32, 185, 166, 0.12), transparent 34%),
    linear-gradient(155deg, #0c1414 0%, #080e0e 54%, #060b0b 100%);
  box-shadow:
    0 24px 70px rgba(0, 0, 0, 0.56),
    0 2px 8px rgba(0, 0, 0, 0.28);
  animation: loadout-pop 200ms ease-out both;
}

.loadout-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 25px 25px 17px;
  border-bottom: 1px solid var(--steward-line);
}

.loadout-kicker {
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.18em;
  color: var(--steward-teal);
  opacity: 0.78;
}

.loadout-head h2 {
  margin: 6px 0 5px;
  font-size: 23px;
  font-weight: 620;
  letter-spacing: -0.035em;
}

.loadout-head p {
  margin: 0;
  max-width: 39ch;
  color: var(--steward-faint);
  font-size: 11px;
  line-height: 1.65;
}

.loadout-close {
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  display: grid;
  place-items: center;
  border: 1px solid var(--steward-line);
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.025);
  color: var(--steward-muted);
  cursor: pointer;
  transition: 150ms ease;
}

.loadout-close:hover {
  border-color: rgba(53, 221, 203, 0.4);
  color: var(--steward-teal);
}

.loadout-tabs {
  display: flex;
  gap: 6px;
  padding: 14px 25px 0;
}

.loadout-tabs button {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 32px;
  padding: 0 13px;
  border: 1px solid transparent;
  border-radius: 999px;
  background: transparent;
  color: var(--steward-faint);
  font-size: 11px;
  cursor: pointer;
  transition: 150ms ease;
}

.loadout-tabs button:hover { color: var(--color-text-primary); background: rgba(255, 255, 255, 0.035); }

.loadout-tabs button.active {
  border-color: rgba(53, 221, 203, 0.3);
  background: rgba(20, 184, 166, 0.09);
  color: var(--steward-teal);
}

.loadout-tabs button span {
  font-family: var(--font-family-mono);
  font-size: 9px;
  opacity: 0.7;
}

.loadout-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 17px 25px 22px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  scrollbar-width: thin;
  scrollbar-color: rgba(53, 221, 203, 0.24) transparent;
}

.loadout-loading {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 26px 4px;
  color: var(--steward-faint);
  font-size: 12px;
}

.loadout-error {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 11px 12px;
  border: 1px solid rgba(248, 113, 113, 0.3);
  border-radius: 9px;
  background: rgba(127, 29, 29, 0.18);
  color: #fca5a5;
  font-size: 11px;
  line-height: 1.5;
}

.loadout-error span { flex: 1; }

.loadout-error button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  border: 1px solid rgba(248, 113, 113, 0.32);
  border-radius: 6px;
  background: transparent;
  color: #fecaca;
  font-size: 10px;
  cursor: pointer;
}

.loadout-section-head {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 5px 2px 2px;
  color: var(--steward-teal);
}

.loadout-section-head span { font-size: 11px; letter-spacing: 0.02em; }

.loadout-section-head em {
  margin-left: auto;
  max-width: 58%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  font-style: normal;
  color: var(--steward-faint);
}

.loadout-row {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 12px;
  border: 1px solid var(--steward-line);
  border-radius: 11px;
  background:
    linear-gradient(135deg, rgba(255, 255, 255, 0.042), rgba(255, 255, 255, 0.012));
  transition: border-color 150ms ease, background 150ms ease;
}

.loadout-row:hover { border-color: rgba(53, 221, 203, 0.25); }

.loadout-row.off { background: rgba(255, 255, 255, 0.018); }

.loadout-icon {
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  display: grid;
  place-items: center;
  border: 1px solid rgba(53, 221, 203, 0.2);
  border-radius: 9px;
  background: rgba(20, 184, 166, 0.08);
  color: var(--steward-teal);
}

.loadout-icon.plugin {
  border-color: rgba(125, 211, 252, 0.22);
  background: rgba(14, 116, 144, 0.12);
  color: #7dd3fc;
}

.loadout-row.off .loadout-icon { opacity: 0.55; }

.loadout-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }

.loadout-name {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  color: var(--color-text-primary);
  font-size: 12.5px;
  font-weight: 560;
}

.loadout-version {
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  color: var(--steward-faint);
  border: 1px solid var(--steward-line);
  border-radius: 4px;
  padding: 1px 4px;
}

.loadout-core {
  padding: 1px 5px;
  border: 1px solid rgba(53, 221, 203, 0.3);
  border-radius: 4px;
  color: var(--steward-teal);
  font-family: var(--font-family-mono);
  font-size: 8px;
  letter-spacing: 0.06em;
}

.loadout-pending {
  padding: 1px 5px;
  border: 1px solid rgba(251, 191, 36, 0.4);
  border-radius: 4px;
  color: #fbbf24;
  font-family: var(--font-family-mono);
  font-size: 8px;
  letter-spacing: 0.06em;
}

.loadout-copy p {
  margin: 0;
  color: var(--steward-faint);
  font-size: 10px;
  line-height: 1.55;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.loadout-state {
  flex: 0 0 auto;
  font-family: var(--font-family-mono);
  font-size: 9px;
  color: var(--steward-faint);
}

.loadout-state.on { color: var(--steward-teal); }

.loadout-switch {
  width: 35px;
  height: 19px;
  flex: 0 0 35px;
  position: relative;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.05);
  cursor: pointer;
  transition: 160ms ease;
}

.loadout-switch span {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 13px;
  height: 13px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.48);
  transition: 160ms ease;
}

.loadout-switch.on {
  border-color: rgba(53, 221, 203, 0.55);
  background: rgba(20, 184, 166, 0.32);
  box-shadow: 0 0 12px rgba(20, 184, 166, 0.16);
}

.loadout-switch.on span {
  left: 18px;
  background: #d8fffa;
}

.loadout-switch:disabled { opacity: 0.42; cursor: not-allowed; }

.loadout-lock {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  flex: 0 0 auto;
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 8.5px;
}

.loadout-remove {
  width: 29px;
  height: 29px;
  flex: 0 0 29px;
  display: grid;
  place-items: center;
  border: 1px solid transparent;
  border-radius: 7px;
  background: transparent;
  color: var(--steward-faint);
  cursor: pointer;
  transition: 150ms ease;
}

.loadout-remove:hover {
  border-color: rgba(248, 113, 113, 0.34);
  background: rgba(127, 29, 29, 0.18);
  color: #fca5a5;
}

.loadout-remove:disabled { opacity: 0.4; cursor: not-allowed; }

.loadout-empty {
  padding: 18px 4px;
  color: var(--steward-faint);
  font-size: 11px;
}

.loadout-install {
  margin-top: 4px;
  padding: 13px;
  border: 1px solid rgba(53, 221, 203, 0.18);
  border-radius: 11px;
  background: rgba(20, 184, 166, 0.035);
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.loadout-install-head {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--steward-teal);
  font-size: 11px;
}

.loadout-install-head em {
  margin-left: auto;
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  font-style: normal;
}

.loadout-install-row { display: flex; gap: 8px; }

.loadout-install-row input {
  flex: 1;
  min-width: 0;
  height: 32px;
  padding: 0 10px;
  border: 1px solid var(--steward-line);
  border-radius: 7px;
  background: rgba(0, 0, 0, 0.22);
  color: var(--color-text-primary);
  font-family: var(--font-family-mono);
  font-size: 10px;
  outline: 0;
}

.loadout-install-row input:focus { border-color: rgba(53, 221, 203, 0.45); }
.loadout-install-row input::placeholder { color: var(--steward-faint); }

.loadout-install-row button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 32px;
  padding: 0 11px;
  border: 1px solid rgba(53, 221, 203, 0.36);
  border-radius: 7px;
  background: rgba(20, 184, 166, 0.12);
  color: var(--steward-teal);
  font-size: 10px;
  white-space: nowrap;
  cursor: pointer;
}

.loadout-install-row button:disabled { opacity: 0.4; cursor: not-allowed; }

.loadout-install p {
  margin: 0;
  color: var(--steward-faint);
  font-size: 9.5px;
  line-height: 1.55;
}

.loadout-file-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.loadout-file-pick {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 30px;
  padding: 0 10px;
  border: 1px dashed rgba(53, 221, 203, 0.4);
  border-radius: 7px;
  background: rgba(20, 184, 166, 0.08);
  color: var(--steward-teal);
  font-size: 10px;
  white-space: nowrap;
  cursor: pointer;
  position: relative;
  overflow: hidden;
}

.loadout-file-pick.disabled { opacity: 0.45; cursor: not-allowed; }

.loadout-file-pick input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
  width: 100%;
}

.loadout-file-name {
  flex: 1;
  min-width: 110px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--steward-faint);
  font-size: 9.5px;
}

.loadout-file-row button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 30px;
  padding: 0 10px;
  border: 1px solid rgba(53, 221, 203, 0.36);
  border-radius: 7px;
  background: rgba(20, 184, 166, 0.12);
  color: var(--steward-teal);
  font-size: 10px;
  white-space: nowrap;
  cursor: pointer;
}

.loadout-file-row button:disabled { opacity: 0.4; cursor: not-allowed; }

.loadout-risk {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 8px 9px;
  border: 1px solid rgba(251, 191, 36, 0.26);
  border-radius: 7px;
  background: rgba(251, 191, 36, 0.05);
  color: #fbbf24;
  font-size: 9.5px;
  line-height: 1.5;
  cursor: pointer;
}

.loadout-risk input {
  flex: 0 0 auto;
  width: 13px;
  height: 13px;
  margin: 1px 0 0;
  accent-color: #fbbf24;
}

.loadout-approvals {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
  padding-top: 12px;
  border-top: 1px solid var(--steward-line);
}

.loadout-approval {
  padding: 11px 12px;
  border: 1px solid var(--steward-line);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.025);
}

.loadout-approval.executed { border-color: rgba(53, 221, 203, 0.25); }
.loadout-approval.failed { border-color: rgba(248, 113, 113, 0.3); }

.loadout-approval-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.loadout-approval-kind {
  display: block;
  margin-bottom: 3px;
  color: var(--steward-teal);
  font-family: var(--font-family-mono);
  font-size: 8px;
  letter-spacing: 0.08em;
}

.loadout-approval strong {
  display: block;
  font-size: 11.5px;
  font-weight: 560;
  line-height: 1.45;
}

.loadout-approval-status {
  flex: 0 0 auto;
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 8.5px;
}

.loadout-approval-actions {
  display: flex;
  justify-content: flex-end;
  gap: 7px;
  margin-top: 9px;
}

.loadout-approval-actions .btn { height: 27px; padding: 0 10px; font-size: 10px; }

.loadout-approval-foot {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 7px;
  color: var(--steward-faint);
  font-size: 10px;
}

.loadout-approval-foot span { display: inline-flex; align-items: center; gap: 4px; }
.loadout-approval-foot span.err { color: #fca5a5; }

.loadout-approval-foot button {
  margin-left: auto;
  border: 0;
  background: transparent;
  color: var(--steward-faint);
  font-size: 9px;
  cursor: pointer;
}

.loadout-foot {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 13px 25px 15px;
  border-top: 1px solid var(--steward-line);
  color: var(--steward-faint);
  font-size: 9.5px;
  line-height: 1.55;
}

.loadout-foot svg { flex: 0 0 auto; margin-top: 1px; color: var(--steward-teal); opacity: 0.7; }

/* ── 会话删除确认 ── */

.session-delete-scrim {
  position: fixed;
  inset: 0;
  z-index: 120;
  display: grid;
  place-items: center;
  padding: 28px;
  background:
    radial-gradient(circle at 50% 44%, rgba(248, 113, 113, 0.055), transparent 30rem),
    rgba(1, 6, 6, 0.7);
  backdrop-filter: blur(9px) saturate(0.86);
  animation: session-delete-fade 180ms ease-out both;
}

.session-delete-modal {
  position: relative;
  width: min(600px, 100%);
  max-height: calc(100dvh - 48px);
  overflow: auto;
  border: 1px solid rgba(248, 113, 113, 0.2);
  border-radius: 18px;
  background:
    radial-gradient(circle at 94% -10%, rgba(248, 113, 113, 0.1), transparent 28rem),
    linear-gradient(154deg, #111918 0%, #0a0f0f 52%, #080c0d 100%);
  box-shadow:
    0 46px 120px -40px rgba(0, 0, 0, 0.9),
    0 1px 0 rgba(255, 255, 255, 0.045) inset;
  animation: session-delete-rise 240ms cubic-bezier(0.22, 0.8, 0.3, 1) both;
}

.session-delete-modal:focus { outline: none; }

.session-delete-modal::before {
  content: '';
  position: absolute;
  top: 0;
  left: 24px;
  right: 24px;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(248, 113, 113, 0.65), transparent);
}

.session-delete-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 20px 22px 0;
}

.session-delete-kicker {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: #fca5a5;
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.2em;
  opacity: 0.8;
}

.danger-signal {
  width: 5px;
  height: 5px;
  border-radius: 999px;
  background: #f87171;
  box-shadow: 0 0 8px rgba(248, 113, 113, 0.7);
}

.session-delete-close {
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 1px solid var(--steward-line);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.025);
  color: var(--steward-muted);
  cursor: pointer;
  transition: 150ms ease;
}

.session-delete-close:hover:not(:disabled) {
  border-color: rgba(248, 113, 113, 0.35);
  color: #fca5a5;
}

.session-delete-close:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.session-delete-body {
  display: flex;
  align-items: flex-start;
  gap: 18px;
  padding: 18px 24px 22px;
}

.session-delete-emblem {
  width: 56px;
  height: 56px;
  flex: 0 0 56px;
  display: grid;
  place-items: center;
  margin-top: 2px;
  border: 1px solid rgba(248, 113, 113, 0.3);
  border-radius: 14px;
  background:
    radial-gradient(circle at 50% 34%, rgba(248, 113, 113, 0.16), transparent 70%),
    rgba(248, 113, 113, 0.045);
  color: #fca5a5;
  box-shadow:
    0 0 0 1px rgba(248, 113, 113, 0.04) inset,
    0 14px 32px -22px rgba(248, 113, 113, 0.55);
}

.session-delete-copy {
  min-width: 0;
  flex: 1;
}

.session-delete-copy h2 {
  margin: 0 0 9px;
  color: #f5fbfa;
  font-size: 30px;
  font-weight: 650;
  line-height: 1.15;
  letter-spacing: -0.045em;
}

.session-delete-copy > p {
  max-width: 52ch;
  margin: 0 0 17px;
  color: rgba(228, 241, 238, 0.57);
  font-size: 12.5px;
  line-height: 1.75;
}

.session-delete-target {
  position: relative;
  padding: 12px 14px 12px 16px;
  border: 1px solid var(--steward-line);
  border-left: 2px solid rgba(248, 113, 113, 0.55);
  border-radius: 10px;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.038), rgba(255, 255, 255, 0.012));
  overflow: hidden;
}

.session-delete-target-label {
  display: block;
  margin-bottom: 5px;
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 8px;
  letter-spacing: 0.14em;
  text-transform: uppercase;
}

.session-delete-target strong {
  display: -webkit-box;
  color: var(--color-text-primary);
  font-size: 13.5px;
  font-weight: 560;
  line-height: 1.5;
  overflow: hidden;
  text-overflow: ellipsis;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.session-delete-target-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 7px;
  color: var(--steward-faint);
  font-size: 9.5px;
}

.session-delete-target-id {
  max-width: 46%;
  margin-left: auto;
  overflow: hidden;
  color: rgba(228, 241, 238, 0.28);
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-delete-error {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 11px;
  padding: 9px 11px;
  border: 1px solid rgba(248, 113, 113, 0.32);
  border-radius: 8px;
  background: rgba(248, 113, 113, 0.07);
  color: #fecaca;
  font-size: 10px;
  line-height: 1.55;
}

.session-delete-error svg { flex: 0 0 auto; margin-top: 1px; }

.session-delete-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 15px 22px 18px;
  border-top: 1px solid var(--steward-line);
  background: rgba(0, 0, 0, 0.12);
}

.session-delete-warning {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: rgba(252, 165, 165, 0.65);
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.04em;
}

.session-delete-warning svg { flex: 0 0 auto; }

.session-delete-actions {
  display: flex;
  align-items: center;
  gap: 9px;
}

.session-delete-cancel,
.session-delete-confirm {
  height: 38px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 0 16px;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 560;
  white-space: nowrap;
  cursor: pointer;
  transition: 150ms ease;
}

.session-delete-cancel {
  border: 1px solid var(--steward-line);
  background: rgba(255, 255, 255, 0.028);
  color: var(--steward-muted);
}

.session-delete-cancel:hover:not(:disabled) {
  border-color: rgba(53, 221, 203, 0.28);
  color: var(--color-text-primary);
  background: rgba(255, 255, 255, 0.045);
}

.session-delete-confirm {
  border: 1px solid rgba(248, 113, 113, 0.52);
  background: linear-gradient(180deg, #d94a4f, #a91d24);
  color: #fff5f4;
  box-shadow:
    0 12px 28px -14px rgba(220, 60, 67, 0.75),
    0 1px 0 rgba(255, 255, 255, 0.12) inset;
}

.session-delete-confirm:hover:not(:disabled) {
  filter: brightness(1.08);
  border-color: rgba(252, 165, 165, 0.8);
}

.session-delete-cancel:disabled,
.session-delete-confirm:disabled {
  opacity: 0.52;
  cursor: not-allowed;
}

.session-delete-cancel:focus-visible,
.session-delete-confirm:focus-visible,
.session-delete-close:focus-visible {
  outline: 2px solid rgba(53, 221, 203, 0.55);
  outline-offset: 2px;
}

.session-delete-modal-leave-active .session-delete-modal {
  animation: session-delete-fade-out 150ms ease-in both;
}

@keyframes session-delete-fade {
  from { opacity: 0; }
  to { opacity: 1; }
}

@keyframes session-delete-fade-out {
  from { opacity: 1; }
  to { opacity: 0; }
}

@keyframes session-delete-rise {
  from { opacity: 0; transform: translateY(12px) scale(0.985); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

/* ── 执行权限 ── */

.permission-scrim {
  position: fixed;
  inset: 0;
  z-index: 320;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgba(2, 6, 6, 0.72);
  backdrop-filter: blur(10px);
}

.permission-modal {
  width: min(560px, calc(100vw - 32px));
  overflow: hidden;
  border: 1px solid rgba(53, 221, 203, 0.24);
  border-radius: 18px;
  background:
    radial-gradient(circle at 100% 0%, rgba(32, 185, 166, 0.13), transparent 34%),
    linear-gradient(155deg, #0d1515 0%, #080e0e 58%, #060b0b 100%);
  box-shadow: 0 28px 80px rgba(0, 0, 0, 0.6);
}

.permission-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  padding: 25px 25px 19px;
  border-bottom: 1px solid var(--steward-line);
}

.permission-kicker {
  color: var(--steward-teal);
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.18em;
  opacity: 0.78;
}

.permission-head h2 {
  margin: 7px 0 6px;
  font-size: 24px;
  font-weight: 620;
  letter-spacing: -0.04em;
}

.permission-head p {
  max-width: 38ch;
  margin: 0;
  color: var(--steward-faint);
  font-size: 11px;
  line-height: 1.65;
}

.permission-close {
  display: grid;
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  place-items: center;
  border: 1px solid var(--steward-line);
  border-radius: 9px;
  background: transparent;
  color: var(--steward-muted);
  cursor: pointer;
}

.permission-close:hover { border-color: var(--steward-line-strong); color: var(--steward-teal); }

.permission-options {
  display: grid;
  gap: 10px;
  padding: 19px 20px 4px;
}

.permission-option {
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr) 20px;
  align-items: center;
  gap: 13px;
  width: 100%;
  padding: 15px 16px;
  border: 1px solid var(--steward-line);
  border-radius: 13px;
  background: rgba(255, 255, 255, 0.022);
  color: var(--steward-text);
  text-align: left;
  cursor: pointer;
  transition: 150ms ease;
}

.permission-option:hover:not(:disabled) {
  border-color: rgba(45, 212, 191, 0.34);
  background: rgba(20, 184, 166, 0.055);
}

.permission-option.active {
  border-color: rgba(45, 212, 191, 0.5);
  background: rgba(20, 184, 166, 0.09);
  box-shadow: inset 0 0 0 1px rgba(45, 212, 191, 0.14);
}

.permission-option.direct.active {
  border-color: rgba(45, 212, 191, 0.68);
  background: rgba(20, 184, 166, 0.13);
}

.permission-option:disabled { cursor: wait; opacity: 0.72; }

.permission-option-icon {
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border: 1px solid rgba(45, 212, 191, 0.22);
  border-radius: 10px;
  background: rgba(20, 184, 166, 0.07);
  color: var(--steward-teal);
}

.permission-option-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}

.permission-option-copy strong { font-size: 13.5px; font-weight: 600; }

.permission-option-copy em {
  color: var(--steward-faint);
  font-size: 10.5px;
  font-style: normal;
  line-height: 1.55;
}

.permission-check { color: var(--steward-teal); }

.permission-warning {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  margin: 16px 20px 0;
  padding: 11px 13px;
  border: 1px solid rgba(245, 158, 11, 0.24);
  border-radius: 10px;
  background: rgba(245, 158, 11, 0.06);
  color: #f3c77b;
  font-size: 10.5px;
  line-height: 1.6;
}

.permission-warning svg { flex: 0 0 auto; margin-top: 1px; }

.permission-error {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 12px 20px 0;
  color: #fca5a5;
  font-size: 11px;
}

.permission-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  margin-top: 17px;
  padding: 13px 20px 15px;
  border-top: 1px solid var(--steward-line);
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 9px;
  line-height: 1.5;
}

.permission-foot strong { color: var(--steward-teal); font-weight: 600; }
.permission-foot span:last-child { text-align: right; opacity: 0.64; }

.permission-fade-enter-active,
.permission-fade-leave-active { transition: opacity 160ms ease; }
.permission-fade-enter-from,
.permission-fade-leave-to { opacity: 0; }

/* 管理舱入口在小屏也保留，其余头部链接按原规则收起。 */
.header-actions .header-link.loadout-entry { display: inline-flex; }
.header-actions .header-link.permission-entry { display: inline-flex; }

@media (max-width: 720px) {
  .loadout-float { width: calc(100vw - 24px); }
  .loadout-head { padding: 18px 17px 14px; }
  .permission-scrim { padding: 12px; }
  .permission-head { padding: 20px 18px 16px; }
  .permission-options { padding: 15px 14px 2px; }
  .permission-option { grid-template-columns: 34px minmax(0, 1fr) 18px; padding: 13px 12px; gap: 10px; }
  .permission-warning { margin: 14px 14px 0; }
  .permission-foot { flex-direction: column; align-items: flex-start; gap: 5px; padding: 12px 14px 14px; }
  .permission-foot span:last-child { text-align: left; }
  .loadout-scroll { padding: 14px 17px 18px; }
  .loadout-tabs { padding: 11px 17px 0; }
  .loadout-foot { padding: 11px 17px 13px; }
  .loadout-state { display: none; }
  .session-delete-scrim { padding: 16px; }
  .session-delete-modal { border-radius: 14px; }
  .session-delete-head { padding: 17px 17px 0; }
  .session-delete-body { gap: 13px; padding: 15px 17px 18px; }
  .session-delete-emblem { width: 46px; height: 46px; flex-basis: 46px; border-radius: 11px; }
  .session-delete-copy h2 { font-size: 24px; }
  .session-delete-copy > p { font-size: 12px; margin-bottom: 14px; }
  .session-delete-target-meta { flex-direction: column; align-items: flex-start; gap: 4px; }
  .session-delete-target-id { max-width: 100%; margin-left: 0; }
  .session-delete-foot { flex-direction: column; align-items: stretch; gap: 12px; padding: 13px 17px 16px; }
  .session-delete-warning { order: 0; }
  .session-delete-actions { order: 1; }
  .session-delete-actions > button { flex: 1; }
}

/* ── Long-term memory drawer ───────────────────────────── */
.memory-scrim {
  position: fixed;
  inset: 0;
  z-index: 330;
  display: flex;
  justify-content: flex-end;
  background: rgba(1, 6, 6, 0.66);
  backdrop-filter: blur(8px) saturate(0.9);
}

.memory-drawer {
  width: min(560px, calc(100vw - 24px));
  height: 100dvh;
  display: flex;
  flex-direction: column;
  color: #e4f1ee;
  border-left: 1px solid rgba(53, 221, 203, 0.22);
  background:
    radial-gradient(circle at 100% 0%, rgba(32, 185, 166, 0.13), transparent 28rem),
    linear-gradient(165deg, #0c1515 0%, #080e0e 58%, #060b0b 100%);
  box-shadow: -30px 0 90px rgba(0, 0, 0, 0.55);
}

.memory-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  padding: 24px 20px 16px;
  border-bottom: 1px solid rgba(190, 255, 245, 0.07);
}

.memory-kicker {
  margin-bottom: 7px;
  color: rgba(228, 241, 238, 0.34);
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.15em;
}

.memory-head h2 {
  margin: 0 0 7px;
  font-size: 26px;
  line-height: 1;
  letter-spacing: -0.04em;
}

.memory-head p {
  max-width: 430px;
  margin: 0;
  color: rgba(228, 241, 238, 0.5);
  font-size: 11px;
  line-height: 1.7;
}

.memory-close {
  width: 32px;
  height: 32px;
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  color: rgba(228, 241, 238, 0.55);
  border: 1px solid rgba(190, 255, 245, 0.09);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.025);
  cursor: pointer;
  transition: 150ms ease;
}

.memory-close:hover {
  color: #35ddcb;
  border-color: rgba(53, 221, 203, 0.3);
}

.memory-toolbar {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 14px 20px 9px;
}

.memory-search {
  flex: 1;
  min-width: 0;
  height: 34px;
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 0 10px;
  border: 1px solid rgba(190, 255, 245, 0.09);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.025);
  color: rgba(228, 241, 238, 0.42);
}

.memory-search input {
  width: 100%;
  min-width: 0;
  border: 0;
  outline: 0;
  background: transparent;
  color: #e4f1ee;
  font: inherit;
  font-size: 11px;
}

.memory-search input::placeholder { color: rgba(228, 241, 238, 0.3); }

.memory-refresh,
.memory-new-btn,
.memory-btn {
  height: 34px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 0 11px;
  border: 1px solid rgba(190, 255, 245, 0.1);
  border-radius: 8px;
  color: rgba(228, 241, 238, 0.68);
  background: rgba(255, 255, 255, 0.028);
  font-family: inherit;
  font-size: 10.5px;
  white-space: nowrap;
  cursor: pointer;
  transition: 150ms ease;
}

.memory-refresh:hover:not(:disabled),
.memory-btn:hover:not(:disabled) {
  color: #e4f1ee;
  border-color: rgba(53, 221, 203, 0.3);
}

.memory-new-btn {
  color: #8df3e7;
  border-color: rgba(53, 221, 203, 0.28);
  background: rgba(20, 184, 166, 0.1);
}

.memory-refresh:disabled,
.memory-new-btn:disabled,
.memory-btn:disabled { opacity: 0.45; cursor: default; }

.memory-intro {
  margin: 0 20px;
  padding: 8px 10px;
  border-left: 2px solid rgba(53, 221, 203, 0.32);
  border-radius: 0 6px 6px 0;
  background: rgba(20, 184, 166, 0.045);
  color: rgba(228, 241, 238, 0.4);
  font-size: 9.5px;
  line-height: 1.65;
}

.memory-list {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 20px 16px;
  scrollbar-width: thin;
  scrollbar-color: rgba(53, 221, 203, 0.22) transparent;
}

.memory-card {
  padding: 13px 14px 11px;
  border: 1px solid rgba(190, 255, 245, 0.08);
  border-radius: 11px;
  background: linear-gradient(150deg, rgba(255, 255, 255, 0.035), rgba(255, 255, 255, 0.012));
}

.memory-card.pinned {
  border-color: rgba(53, 221, 203, 0.24);
  box-shadow: inset 2px 0 0 rgba(53, 221, 203, 0.5);
}

.memory-card.editing {
  border-color: rgba(53, 221, 203, 0.32);
}

.memory-create-card { margin: 12px 20px 0; border-style: dashed; }

.memory-card-head {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 8px;
  color: rgba(228, 241, 238, 0.28);
  font-size: 8.5px;
}

.memory-card-head .mono { font-family: var(--font-family-mono); }

.memory-scope {
  padding: 1px 5px;
  border: 1px solid rgba(190, 255, 245, 0.1);
  border-radius: 3px;
  color: rgba(228, 241, 238, 0.34);
  font-size: 8px;
  letter-spacing: 0.04em;
}

.memory-time { margin-left: auto; }

.memory-title {
  margin: 0 0 4px;
  color: #8df3e7;
  font-size: 12px;
  font-weight: 650;
  letter-spacing: 0.01em;
}

.memory-text {
  margin: 0;
  color: rgba(228, 241, 238, 0.8);
  font-size: 11px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
}

.memory-title-edit,
.memory-text-edit,
.memory-tags-edit {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid rgba(190, 255, 245, 0.12);
  border-radius: 7px;
  outline: 0;
  color: #e4f1ee;
  background: rgba(0, 0, 0, 0.24);
  font-family: inherit;
  font-size: 11px;
  line-height: 1.65;
  transition: border-color 150ms ease;
}

.memory-title-edit,
.memory-tags-edit { height: 32px; padding: 0 9px; }
.memory-text-edit { margin-top: 7px; padding: 8px 9px; resize: vertical; min-height: 84px; }
.memory-tags-edit { margin-top: 7px; }

.memory-title-edit:focus,
.memory-text-edit:focus,
.memory-tags-edit:focus { border-color: rgba(53, 221, 203, 0.42); }

.memory-create-card .memory-text-edit { margin-top: 7px; }

.memory-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 8px;
}

.memory-tags span {
  padding: 1px 6px;
  border: 1px solid rgba(53, 221, 203, 0.16);
  border-radius: 99px;
  color: rgba(141, 243, 231, 0.62);
  background: rgba(20, 184, 166, 0.055);
  font-size: 8.5px;
}

.memory-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
}

.memory-actions .memory-btn { height: 28px; padding: 0 9px; font-size: 9.5px; }

.memory-btn.primary {
  color: #062a27;
  border-color: rgba(53, 221, 203, 0.62);
  background: linear-gradient(180deg, #59eedd, #28bcad);
  font-weight: 650;
}

.memory-btn.primary:hover:not(:disabled) {
  color: #031f1c;
  border-color: #8df3e7;
}

.memory-btn.danger { color: rgba(252, 165, 165, 0.74); }
.memory-btn.danger:hover:not(:disabled) {
  color: #fecaca;
  border-color: rgba(248, 113, 113, 0.34);
}

.memory-empty-state {
  padding: 22px 20px;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
}

.memory-empty {
  margin: 0;
  padding: 18px 20px;
  color: rgba(228, 241, 238, 0.45);
  font-size: 10.5px;
  line-height: 1.7;
}

.memory-empty-state .memory-empty { padding: 0; }

.memory-foot {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 11px 20px 14px;
  border-top: 1px solid rgba(190, 255, 245, 0.07);
  color: rgba(228, 241, 238, 0.34);
  font-size: 9px;
}

.memory-foot .mono {
  margin-left: auto;
  font-family: var(--font-family-mono);
  letter-spacing: 0.08em;
}

.memory-fade-enter-active,
.memory-fade-leave-active { transition: opacity 180ms ease; }
.memory-fade-enter-from,
.memory-fade-leave-to { opacity: 0; }

@media (max-width: 720px) {
  .memory-drawer { width: 100vw; border-left: 0; }
  .memory-head { padding: 18px 16px 13px; }
  .memory-head h2 { font-size: 22px; }
  .memory-toolbar { padding: 12px 16px 8px; }
  .memory-intro { margin: 0 16px; }
  .memory-list { padding: 10px 16px 14px; }
  .memory-create-card { margin: 10px 16px 0; }
}

@media (prefers-reduced-motion: reduce) {
  .empty-state,
  .message,
  .approval-section,
  .job-section,
  .message.user,
  .message.assistant { animation: none; }
  .orb-ring { animation: none; }
  .quick-card,
  .artifact-card,
  .side-link,
  .send-button { transition: none; }
  .session-delete-scrim,
  .session-delete-modal { animation: none; }
  .chat-stage { scroll-behavior: auto; }
}

@keyframes spin { to { transform: rotate(360deg); } }
@keyframes orbit { to { transform: rotate(360deg); } }
@keyframes dot-pulse { 0%, 80%, 100% { opacity: 0.35; transform: translateY(0); } 40% { opacity: 1; transform: translateY(-2px); } }
@keyframes rise-in { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }

@media (max-width: 1220px) {
  .empty-stage { grid-template-columns: 1fr; }
  .operator-bay { display: none; }
  .empty-state { max-width: 820px; text-align: center; }
  .empty-orb { margin: 0 auto 26px; }
  .empty-lede { margin: 17px auto 30px; }
  .quick-grid { max-width: 680px; margin: 0 auto; }
  .capability-strip { justify-content: center; margin: 26px auto 0; }
}

@media (max-width: 980px) {
  .steward-sidebar { width: 268px; flex-basis: 268px; }
  .header-actions .header-link { display: none; }
  .steward-header { padding: 0 24px; }
  .chat-stage { padding: 30px 24px 8px; }
  .composer-area { padding: 12px 24px 14px; }
  .composer-hint { display: none; }
  .header-title h1 { max-width: 56vw; }
}

@media (max-width: 720px) {
  .steward-shell { flex-direction: column; min-height: 100dvh; }
  .steward-sidebar {
    width: 100%;
    flex: 0 0 auto;
    height: auto;
    max-height: 36vh;
    padding: 12px;
    border-right: 0;
    border-bottom: 1px solid var(--steward-line);
  }
  .brand-row { padding-bottom: 12px; }
  .search-box { margin-bottom: 10px; }
  .session-list { max-height: 110px; }
  .sidebar-foot { display: none; }
  .steward-header { height: 64px; flex-basis: 64px; padding: 0 15px; }
  .header-kicker { display: none; }
  .header-title h1 { font-size: 17px; max-width: 56vw; }
  .health-pill { font-size: 8px; padding: 0 8px; height: 27px; }
  .chat-stage { padding: 22px 15px 8px; }
  .message-list { gap: 24px; }
  .assistant-body { padding: 16px 15px 15px; }
  .message-head { margin-left: 2px; }
  .empty-state { margin-top: 20px; }
  .empty-state h2 { font-size: 31px; }
  .quick-grid { grid-template-columns: 1fr; }
  .quick-card { min-height: 66px; }
  .composer-area { padding: 8px 12px 12px; }
  .composer-bar { gap: 8px; padding: 2px 8px 8px 9px; }
  .composer-tool { padding: 0 8px; }
  .composer-tool em { display: none; }
  .composer-note { display: none; }
  .composer-signature { margin-left: auto; }
  .capability-strip { gap: 7px; }
  .artifact-grid { grid-template-columns: 1fr; }
}
</style>
