<script setup lang="ts">
import { reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { changePasswordApi } from '@/api/auth'
import { apiErrorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { roleName } from '@/types/api'
import { useCampusStore } from '@/stores/campuses'
import { useRouter } from 'vue-router'
const auth=useAuthStore(),router=useRouter(),loading=ref(false),campusStore=useCampusStore()
const form=reactive({current_password:'',new_password:'',confirm_password:''})
async function submit(){
 if(form.new_password.length<8||form.new_password.length>64){ElMessage.warning('新密码长度须为 8—64 位');return}
 if(form.new_password!==form.confirm_password){ElMessage.warning('两次输入的新密码不一致');return}
 loading.value=true
 try{await changePasswordApi({current_password:form.current_password,new_password:form.new_password});await ElMessageBox.alert('密码已修改，请使用新密码重新登录。','修改成功',{confirmButtonText:'重新登录',type:'success'});auth.logout();router.replace('/login')}
 catch(e){ElMessage.error(apiErrorMessage(e))}finally{loading.value=false}
}
</script>
<template><div class="page-wrap"><div class="page-heading"><div><div class="eyebrow">PERSONAL CENTER</div><h1>账户设置</h1><p>查看账户信息并管理登录密码</p></div></div><div class="two-col"><el-card class="soft-card"><template #header><b>账户信息</b></template><div class="profile-head"><div class="profile-avatar">{{auth.user?.username.slice(0,1).toUpperCase()}}</div><div><h3>{{auth.user?.username}}</h3><el-tag>{{roleName(auth.user?.role||'')}}</el-tag></div></div><el-descriptions :column="1" border><el-descriptions-item label="所属校区">{{campusStore.name(auth.user?.home_campus_id||'')}}</el-descriptions-item><el-descriptions-item label="账户编号"><span class="mono">{{auth.user?.user_id}}</span></el-descriptions-item><el-descriptions-item label="可管理校区">{{auth.user?.campus_scope.length ? auth.user.campus_scope.map(campusStore.name).join('、') : '无'}}</el-descriptions-item></el-descriptions></el-card><el-card class="soft-card"><template #header><b>修改登录密码</b></template><el-form label-position="top"><el-form-item label="当前密码"><el-input v-model="form.current_password" type="password" show-password autocomplete="current-password" /></el-form-item><el-form-item label="新密码"><el-input v-model="form.new_password" type="password" show-password autocomplete="new-password" /></el-form-item><el-form-item label="确认新密码"><el-input v-model="form.confirm_password" type="password" show-password autocomplete="new-password" /></el-form-item><p class="form-tip">密码长度为 8—64 位，修改成功后需要重新登录。</p><el-button type="primary" :loading="loading" @click="submit">确认修改</el-button></el-form></el-card></div></div></template>
