/**
 * 趣味宜忌 —— 把传统黄历事项翻译成现代生活语言。
 * 命中映射则给出趣味版说法，未命中原样返回。
 */

export const YI_MAP = {
  祭祀: { fun: '给生活一点仪式感', emoji: '🕯️' },
  祈福: { fun: '转发这条锦鲤', emoji: '🐟' },
  求嗣: { fun: '许个小愿望', emoji: '🌟' },
  开光: { fun: '给新物品除个bug', emoji: '✨' },
  出行: { fun: '出门走走，晒晒太阳', emoji: '🚶' },
  旅行: { fun: '来一场说走就走', emoji: '🧳' },
  求财: { fun: '搞钱，冲！', emoji: '💰' },
  交易: { fun: '该下单的下单', emoji: '🛒' },
  纳财: { fun: '收账/回款好日子', emoji: '💵' },
  开市: { fun: '开业/上新大吉', emoji: '🏪' },
  挂匾: { fun: '立个显眼的Flag', emoji: '🚩' },
  立券: { fun: '签合同顺利', emoji: '📝' },
  嫁娶: { fun: '婚恋相关都顺', emoji: '💑' },
  纳采: { fun: '适合表白/提亲', emoji: '💌' },
  订盟: { fun: '定下重要约定', emoji: '🤝' },
  会亲友: { fun: '约饭！约饭！', emoji: '🍲' },
  安床: { fun: '换个新床品，睡个好觉', emoji: '🛏️' },
  移徙: { fun: '搬家/换工位都顺', emoji: '🏠' },
  入宅: { fun: '新家暖屋', emoji: '🏡' },
  动土: { fun: '动手开工', emoji: '⛏️' },
  修造: { fun: '装修/修理不翻车', emoji: '🔧' },
  装修: { fun: '装修开工大吉', emoji: '🛠️' },
  盖屋: { fun: '搭建新窝', emoji: '🏗️' },
  上梁: { fun: '大工程关键节点', emoji: '🪚' },
  竖柱: { fun: '立柱开工', emoji: '🏗️' },
  掘井: { fun: '挖一口知识深井', emoji: '🕳️' },
  栽种: { fun: '种绿植/立新计划', emoji: '🌱' },
  纳畜: { fun: '撸猫逗狗好日子', emoji: '🐶' },
  牧养: { fun: '伺候毛孩子', emoji: '🐾' },
  治病: { fun: '看诊/体检都顺利', emoji: '💊' },
  求医: { fun: '及时就医，别硬扛', emoji: '🏥' },
  针灸: { fun: '针灸按摩放松局', emoji: '🪡' },
  破屋: { fun: '拆掉旧东西', emoji: '🧨' },
  坏垣: { fun: '推倒重来', emoji: '💥' },
  拆卸: { fun: '断舍离的好日子', emoji: '🗑️' },
  扫舍: { fun: '大扫除，扫走晦气', emoji: '🧹' },
  入学: { fun: '开学/上课状态好', emoji: '🎒' },
  习艺: { fun: '学新技能上手快', emoji: '📚' },
  裁衣: { fun: '买衣服不上当', emoji: '👕' },
  冠笄: { fun: '换个新发型', emoji: '💇' },
  剃头: { fun: '理发大吉', emoji: '💈' },
  酝酿: { fun: '酿酒/腌菜/发酵一切', emoji: '🍶' },
  畋猎: { fun: '户外撒欢', emoji: '🏹' },
  取渔: { fun: '垂钓休闲局', emoji: '🎣' },
  起基: { fun: '项目奠基启动', emoji: '📐' },
  经络: { fun: '疏通经络，做个SPA', emoji: '💆' },
  开池: { fun: '蓄水储物皆宜', emoji: '💧' },
  造仓: { fun: '囤货整理仓库', emoji: '📦' },
  安机械: { fun: '装机/调试设备顺利', emoji: '🖥️' },
  造车器: { fun: '保养爱车', emoji: '🚗' },
  出火: { fun: '开火做饭好日子', emoji: '🔥' },
  安香: { fun: '点香祈愿', emoji: '🪔' },
  立碑: { fun: '立碑纪念', emoji: '🪦' },
}

export const JI_MAP = {
  破土: { fun: '别跟旧事过不去', emoji: '⛏️' },
  安葬: { fun: '沉重话题先放放', emoji: '🪦' },
  启钻: { fun: '别翻旧账', emoji: '🕳️' },
  行丧: { fun: '丧气事绕道走', emoji: '😞' },
  开市: { fun: '开业上新缓一缓', emoji: '🏪' },
  立券: { fun: '签合同多看两眼', emoji: '📝' },
  交易: { fun: '剁手前冷静一下', emoji: '💳' },
  纳财: { fun: '大额进出缓一缓', emoji: '💸' },
  出行: { fun: '远行宜慎重', emoji: '🧳' },
  嫁娶: { fun: '感情大事缓一缓', emoji: '💏' },
  纳采: { fun: '表白结果未必理想', emoji: '💌' },
  探病: { fun: '探病改天再去', emoji: '🏥' },
  词讼: { fun: '别打嘴仗、别上法庭', emoji: '⚖️' },
  动土: { fun: '施工容易出岔子', emoji: '🚧' },
  修造: { fun: '修理容易越修越坏', emoji: '🔧' },
  装修: { fun: '装修暂缓为妙', emoji: '🛠️' },
  移徙: { fun: '搬家容易折腾', emoji: '📦' },
  入宅: { fun: '入住新居再等等', emoji: '🏡' },
  安床: { fun: '换床品改天吧', emoji: '🛏️' },
  上梁: { fun: '关键工程往后放', emoji: '🏗️' },
  栽种: { fun: '种啥蔫啥的日子', emoji: '🥀' },
  治病: { fun: '小病别拖也别乱治', emoji: '💊' },
  针灸: { fun: '今天不适合扎针', emoji: '🪡' },
  开渠: { fun: '水路管道少折腾', emoji: '🚰' },
  穿井: { fun: '打井不吉', emoji: '🕳️' },
  破屋: { fun: '别拆别砸，手会停不下来', emoji: '🧨' },
  剃头: { fun: '理发容易翻车', emoji: '💈' },
  冠笄: { fun: '换发型慎重', emoji: '💇' },
  会亲友: { fun: '聚会容易聊崩', emoji: '🎭' },
  赴任: { fun: '新官上任缓一缓', emoji: '💼' },
  求医: { fun: '择日再看更稳妥', emoji: '🏥' },
  祈福: { fun: '许愿灵验度打折', emoji: '🙏' },
  祭祀: { fun: '仪式感改日补上', emoji: '🕯️' },
  纳畜: { fun: '接新宠物再等等', emoji: '🐾' },
  开光: { fun: '开光仪式改日', emoji: '✨' },
  上册受封: { fun: '重要任命暂缓', emoji: '📜' },
  临政亲民: { fun: '今天不适合训话', emoji: '👔' },
  安机械: { fun: '新设备调试易翻车', emoji: '🖥️' },
  造车器: { fun: '买车修车再等等', emoji: '🚗' },
}

export function funYi(items) {
  return (items || []).map((it) => {
    const m = YI_MAP[it]
    return { text: it, fun: m ? m.fun : null, emoji: m ? m.emoji : '✅' }
  })
}

export function funJi(items) {
  return (items || []).map((it) => {
    const m = JI_MAP[it]
    return { text: it, fun: m ? m.fun : null, emoji: m ? m.emoji : '⛔' }
  })
}

/** 五行对应的幸运色 */
export const WUXING_LUCKY = {
  木: { colors: ['青色', '绿色', '薄荷绿'], hex: '#3ecf8e', items: ['一株新绿植', '一件绿色单品'] },
  火: { colors: ['红色', '橙色', '亮粉'], hex: '#ff6f6f', items: ['一杯美式', '一件红色配饰'] },
  土: { colors: ['黄色', '米色', '卡其'], hex: '#d9a02f', items: ['一顿好饭', '一件大地色单品'] },
  金: { colors: ['白色', '金色', '银色'], hex: '#e8e8f0', items: ['一件白色单品', '一枚亮闪闪的小物'] },
  水: { colors: ['黑色', '蓝色', '深灰'], hex: '#4f7fe0', items: ['一杯清水多喝水', '一件蓝色单品'] },
}
