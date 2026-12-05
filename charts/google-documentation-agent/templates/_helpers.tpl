{{- define "google-documentation-agent.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "google-documentation-agent.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name (include "google-documentation-agent.name" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "google-documentation-agent.labels" -}}
app.kubernetes.io/name: {{ include "google-documentation-agent.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/part-of: google-documentation-agent
{{- end -}}

{{- define "google-documentation-agent.selectorLabels" -}}
app.kubernetes.io/name: {{ include "google-documentation-agent.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: marketplace-handler
{{- end -}}

{{- define "google-documentation-agent.serviceAccountName" -}}
{{- if .Values.handler.serviceAccount.create -}}
{{- default (include "google-documentation-agent.fullname" .) .Values.handler.serviceAccount.name -}}
{{- else -}}
{{- default "default" .Values.handler.serviceAccount.name -}}
{{- end -}}
{{- end -}}
