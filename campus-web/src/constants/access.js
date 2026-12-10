/**
 * 角色 → 模块 / 权限矩阵
 *
 * 与后端 Roles.java 的权限点保持一致；前端只用于展示与菜单过滤，
 * 真正的越权拦截仍在服务端。
 */
export const ROLE_ACCESS = {
  学生: {
    accent: '#38bdf8',
    scope: '仅本人事项',
    modules: ['工作台', '智能办事', '办事大厅', '我的事项', '校园问答', '办事指南'],
    permissions: [
      { key: 'application:create', label: '发起事项', scope: '本人' }
    ],
    actions: ['一句话匹配事项', '填写表单与上传材料', '查看办理进度', '待审批阶段撤销']
  },
  辅导员: {
    accent: '#a78bfa',
    scope: '全校事项（审批）',
    modules: ['工作台', '审批中心', '办事大厅', '校园问答', '办事指南'],
    permissions: [
      { key: 'application:viewall', label: '查看全校事项', scope: '全校' },
      { key: 'application:approve', label: '审批通过 / 驳回', scope: '全校' }
    ],
    actions: ['查看待审批事项', '核对表单与材料', '通过后流转办事员', '驳回并填写原因']
  },
  办事员: {
    accent: '#34d399',
    scope: '全校事项（办理）',
    modules: ['工作台', '受理台', '办事大厅', '校园问答', '办事指南'],
    permissions: [
      { key: 'application:viewall', label: '查看全校事项', scope: '全校' },
      { key: 'application:handle', label: '办结 / 退回', scope: '全校' }
    ],
    actions: ['接收办理中事项', '核对材料', '填写办理结果并办结', '退回并填写原因']
  },
  管理员: {
    accent: '#fbbf24',
    scope: '全部事项与平台配置',
    modules: [
      '工作台',
      '全部事项',
      '办事大厅',
      '账号审批',
      '角色与权限',
      '观测与评估',
      '校园问答',
      '办事指南'
    ],
    permissions: [
      { key: 'application:viewall', label: '查看全部事项', scope: '全部' },
      { key: 'application:approve', label: '审批事项', scope: '全部' },
      { key: 'application:handle', label: '办理事项', scope: '全部' },
      { key: 'user:manage', label: '账号审批与角色分配', scope: '全部' },
      { key: 'ops:view', label: '观测与评估', scope: '全部' }
    ],
    actions: ['全局事项追踪', '审批与角色分配', '知识库与模型观测', '运行自动评估']
  }
}

export const ACCESS_MODULES = [
  '工作台',
  '智能办事',
  '办事大厅',
  '事项中心',
  '校园问答',
  '办事指南',
  '账号审批',
  '角色与权限',
  '观测与评估'
]

/** 模块 × 角色矩阵；事项中心按角色显示不同名称与数据范围 */
export const MODULE_MATRIX = [
  { module: '工作台', desc: '角色化统计与快捷入口', 学生: '本人', 辅导员: '全校', 办事员: '全校', 管理员: '全局' },
  { module: '智能办事', desc: '一句话匹配事项、预填表单', 学生: '可用', 辅导员: '—', 办事员: '—', 管理员: '—' },
  { module: '办事大厅', desc: '9 类事项目录与办理入口', 学生: '可发起', 辅导员: '可查看', 办事员: '可查看', 管理员: '可查看' },
  { module: '事项中心', desc: '我的事项 / 审批中心 / 受理台 / 全部事项', 学生: '本人', 辅导员: '待审批', 办事员: '办理中', 管理员: '全部' },
  { module: '校园问答', desc: '知识库检索问答', 学生: '可用', 辅导员: '可用', 办事员: '可用', 管理员: '可用' },
  { module: '办事指南', desc: '办事指南与政策检索', 学生: '可用', 辅导员: '可用', 办事员: '可用', 管理员: '可用' },
  { module: '账号审批', desc: '注册审批与角色分配', 学生: '—', 辅导员: '—', 办事员: '—', 管理员: '可用' },
  { module: '角色与权限', desc: '模块与权限点总览', 学生: '—', 辅导员: '—', 办事员: '—', 管理员: '可用' },
  { module: '观测与评估', desc: '调用链、指标与自动评测', 学生: '—', 辅导员: '—', 办事员: '—', 管理员: '可用' }
]

export const PERMISSION_MATRIX = [
  { key: 'application:create', label: '发起事项', desc: '创建申请单、上传材料', 学生: true, 辅导员: false, 办事员: false, 管理员: false },
  { key: 'application:viewall', label: '查看全校事项', desc: '跨用户查看申请单与流转记录', 学生: false, 辅导员: true, 办事员: true, 管理员: true },
  { key: 'application:approve', label: '审批事项', desc: '通过或驳回待审批事项', 学生: false, 辅导员: true, 办事员: false, 管理员: true },
  { key: 'application:handle', label: '办理事项', desc: '办结或退回办理中事项', 学生: false, 辅导员: false, 办事员: true, 管理员: true },
  { key: 'user:manage', label: '账号与角色', desc: '审批账号、分配与调整角色', 学生: false, 辅导员: false, 办事员: false, 管理员: true },
  { key: 'ops:view', label: '观测与评估', desc: '查看调用链、指标并运行评测', 学生: false, 辅导员: false, 办事员: false, 管理员: true }
]
