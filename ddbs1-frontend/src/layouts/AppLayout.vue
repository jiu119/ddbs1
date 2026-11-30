<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { roleName } from '@/types/api'
import { useCampusStore } from '@/stores/campuses'
import { SwitchButton } from '@element-plus/icons-vue'
const auth = useAuthStore(), route = useRoute(), router = useRouter(), campusStore = useCampusStore()
onMounted(() => campusStore.load())
const all = [{to:'/books',label:'书目查询',roles:['READER','LIBRARIAN','SYS_ADMIN']},{to:'/cross-campus',label:'跨校区馆藏',roles:['READER','LIBRARIAN','SYS_ADMIN']},{to:'/hot-ranks',label:'热门图书',roles:['READER','LIBRARIAN','SYS_ADMIN']}]
const links = computed(() => {
 const role = auth.user?.role
 const extra = role === 'READER' ? [{to:'/loans',label:'我的借阅',roles:['READER']},{to:'/reservations',label:'我的预约',roles:['READER']}] : role === 'LIBRARIAN' ? [{to:'/inventory',label:'馆藏管理',roles:['LIBRARIAN']},{to:'/loans',label:'借阅与归还',roles:['LIBRARIAN']},{to:'/reservations',label:'预约管理',roles:['LIBRARIAN']},{to:'/transfers',label:'馆藏调拨',roles:['LIBRARIAN']},{to:'/stats',label:'流通统计',roles:['LIBRARIAN']}] : [{to:'/readers',label:'读者账户',roles:['SYS_ADMIN']},{to:'/campuses',label:'校区管理',roles:['SYS_ADMIN']},{to:'/stats',label:'全局统计',roles:['SYS_ADMIN']},{to:'/system',label:'集群状态',roles:['SYS_ADMIN']}]
 return [...all,...extra,{to:'/account',label:'账户设置',roles:['READER','LIBRARIAN','SYS_ADMIN']}].filter(x => !!role && x.roles.includes(role))
})
const title = computed(() => links.value.find(x => x.to === route.path)?.label || '工作台')
function logout(){auth.logout();router.replace('/login')}
</script>
<template>
 <div class="shell">
  <aside class="sidebar">
   <div class="brand"><span class="brand-mark">D</span><div><b>阅享</b><small>三校区图书服务</small></div></div>
   <div class="campus-chip"><span class="dot"></span>{{ auth.user?.role === 'SYS_ADMIN' ? '全校区管理' : campusStore.name(auth.user?.home_campus_id || '') }}</div>
   <div class="nav-label">服务导航</div>
   <router-link v-for="item in links" :key="item.to" :to="item.to" class="nav-link" active-class="active"><span class="nav-dot"></span>{{ item.label }}</router-link>
   <div class="sidebar-bottom"><div class="avatar-small">{{ auth.user?.username?.slice(0,1).toUpperCase() }}</div><div class="user-mini"><b>{{ auth.user?.username }}</b><small>{{ roleName(auth.user?.role || '') }}</small></div><el-button text circle @click="logout" title="退出登录"><el-icon><SwitchButton /></el-icon></el-button></div>
  </aside>
  <main class="main"><header class="topbar"><div><div class="breadcrumb">图书服务平台 / {{ title }}</div><h2>{{ title }}</h2></div><div class="top-actions"><span class="user-greeting">你好，{{ auth.user?.username }}</span><el-tag round effect="light">{{ roleName(auth.user?.role || '') }}</el-tag><el-button text @click="router.push('/account')">账户设置</el-button></div></header><section class="content"><router-view /></section><footer class="footer">让每一本好书，都能被需要它的人找到</footer></main>
 </div>
</template>
