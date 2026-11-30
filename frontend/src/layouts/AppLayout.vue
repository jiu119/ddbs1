<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { campusName } from '@/types/api'
const auth=useAuthStore(), route=useRoute(), router=useRouter()
const links=computed(()=>[{to:'/books',label:'书目查询',roles:['READER','LIBRARIAN','SYS_ADMIN']},{to:'/cross-campus',label:'跨校区馆藏',roles:['READER','LIBRARIAN','SYS_ADMIN']},{to:'/inventory',label:'馆藏管理',roles:['LIBRARIAN']},{to:'/borrow',label:'借阅办理',roles:['READER','LIBRARIAN']},{to:'/return',label:'归还办理',roles:['READER','LIBRARIAN']}].filter(x=>auth.user && x.roles.includes(auth.user.role)))
const title=computed(()=>links.value.find(x=>x.to===route.path)?.label||'业务工作台')
function logout(){auth.logout();router.replace('/login')}
</script>
<template><div class="shell"><aside class="sidebar"><div class="brand"><span class="brand-mark">D</span><div><b>DDBS</b><small>三校区分布式图书系统</small></div></div><div class="side-campus">● {{ auth.user?.role==='SYS_ADMIN'?'系统管理':campusName(auth.user?.home_campus_id||'') }}</div><div class="nav-label">业务功能</div><router-link v-for="l in links" :key="l.to" :to="l.to" class="nav-link" active-class="active">{{ l.label }}</router-link><div class="side-bottom">Vue 3 · TypeScript · Axios<br>业务数据来自后端 API</div></aside><main class="main"><header class="topbar"><div><small>工作空间 /</small><b>{{ title }}</b></div><div class="account"><span>{{ auth.user?.username }}</span><el-tag size="small">{{ auth.user?.role }}</el-tag><el-button text @click="logout">退出</el-button></div></header><section class="content"><router-view/></section><footer class="footer">DDBS · 三校区分布式图书借阅与馆藏查询系统</footer></main></div></template>
