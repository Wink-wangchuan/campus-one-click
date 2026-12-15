// 三个入口固定使用同一地址，不向预约系统传入问题、身份或会话参数。
export const labLink = Object.freeze({
  href: 'https://lab.nebulark.me/',
  target: '_blank',
  rel: 'noopener noreferrer',
  'aria-label': '实验室机房预约（在新标签页打开）'
})

const room = /机房|实验室|实训室|电脑室|微机室|计算机教室|电脑教室|上机|labwise/
const otherBusiness = /报修|维修|坏了|故障|断网|漏水|停电|工单|校园卡|请假|成绩单|在读证明|奖学金|会议室|体育馆|图书馆|考试|教室|场地/
const negative = /不想|不要|不需要|不打算|不用|暂不|先不|不去|不约|不预约|不打开|并非|不是|别[帮给去让再打约跳预]|无需/
const inquiry = /\?|怎么|怎样|如何|哪|什么|为何|能否|可否|是否|吗|么|多久|多少|几[点天时]|提前|流程|规则|规定|要求|条件|费用|收费|限时|权限/
const existingBooking = /不了|失败|不能|不行|打不开|空闲|还有空|查询|查看|记录|取消|撤销|改签|已约|已预约|预约了|预约过|预约成功|签到/
const booking = /预约|预订|预定|借用|申请使用|机房上机|想约|[借约订](?:[一两]?[个间下]|机房|实验室|实训室|电脑室|微机室|上机|明天|今天|后天|周|下周|今[晚早])/
const followUp = /^(?:那就?|好[的啊]?|现在|直接|请|帮我|给我)*(?:去预约|打开|打开吧|打开链接|打开系统|带我去|跳转|立即预约|前往预约|我要预约|我想预约)$/

export function labIntent(text, previousLab = false) {
  // “在吗？我想预约机房”的问号属于问候，仍保留实际诉求中的疑问与否定。
  const q = text.normalize('NFKC').toLowerCase().trim()
    .replace(/^(?:你好|您好|嗨|哈喽|在吗|在嘛|hello|hi)[呀啊]?[\s,。!?~👋]+/u, '')
    .replace(/[\s,。!]+/g, '')
  // 仅紧接上一条 LabWise 提示时接受省略对象的“帮我打开”。
  if (previousLab && followUp.test(q)) return 'open'
  if (!room.test(q) || negative.test(q)) return null
  if (otherBusiness.test(q.replace(/计算机教室|电脑教室/g, ''))) return null

  if (/能约|可约|可以约|怎么约|如何约|空闲时段/.test(q)) return 'guide'
  const isLabWise = q.includes('labwise')
  const wantsBooking = booking.test(q)
  if (!wantsBooking && !isLabWise) return null
  if (inquiry.test(q) || existingBooking.test(q)) return 'guide'
  if (!wantsBooking && q !== 'labwise' && !/打开|跳转|进入|带我去|前往|直达/.test(q)) {
    return 'guide'
  }
  return 'open'
}

// 点击或回车时同步打开，避免异步匹配过程中丢失浏览器的用户激活状态。
export function routeLabRequest(text, previousLab) {
  const intent = labIntent(text, previousLab)
  if (intent === 'open') {
    window.open(labLink.href, labLink.target, 'noopener,noreferrer')
  }
  return intent
}
