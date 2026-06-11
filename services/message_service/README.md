# 메시지 서비스

내구성 있는 DynamoDB Outbox 이벤트와 비동기 FCM 푸시 전달을 사용해 메시지와 하트를 저장하는 FastAPI 서비스입니다.

## 런타임 흐름
```text
API 요청
-> Messages 또는 Hearts 저장
-> OutboxEvents 저장
-> Push Worker 폴링
-> FCM 전달
-> Outbox 상태 업데이트
```

현재 포트폴리오 코드는 메시지나 하트를 보내기 전에 친구 전용 / `ACCEPTED` 검증을 강제하지 않습니다.

## 구조
- `apps/msg_service`: FastAPI API
- `apps/push_worker`: FCM 알림을 전송하는 Outbox 폴링 워커
- `shared`: 공통 설정, DynamoDB 헬퍼, ID, 타임스탬프, 모델, 푸시 템플릿
- `deploy/k8s`: 공개 예시 Kubernetes 매니페스트
- `docs`: 포트폴리오 검토용 구현 메모

## 환경 변수
- `AWS_REGION`
- `DDB_MESSAGES_TABLE`
- `DDB_HEARTS_TABLE`
- `DDB_OUTBOX_TABLE`
- `DDB_DEVICE_TOKENS_TABLE`
- `DDB_FRIENDS_TABLE`
- `DDB_AUDIT_TABLE`
- `DDB_USER_FRIENDS_GSI` (선택 사항, 기본값 `GSI1`)
- `FCM_SERVICE_ACCOUNT_JSON` (워커, Firebase 서비스 계정 JSON 문자열)
- `FCM_PROJECT_ID` (워커)
- `AUDIT_TTL_DAYS` (기본값 `7`)

## DynamoDB 키
- Messages: `pk=RECEIVER#<to_user_id>`, `sk=<created_at>#<message_id>`
- Hearts: `pk=RECEIVER#<to_user_id>`, `sk=<created_at>#<heart_id>`
- DeviceTokens: `pk=USER#<user_id>`, `sk=TOKEN`
- OutboxEvents: `pk=EVENT#<event_id>`, `sk=EVENT`, `status=PENDING|PROCESSING|RETRY|SENT|FAILED`
  - GSI `status-index`는 파티션 키로 `status`를 사용합니다.

## 공개 매니페스트 참고 사항
`deploy/k8s`의 Kubernetes 매니페스트는 공개 포트폴리오 저장소를 위한 예시입니다. 배포 전에 플레이스홀더 AWS 계정 ID, IAM 역할 ARN, ECR 이미지 URL, 테이블 이름, Firebase 시크릿 참조를 교체해야 합니다.

## 로컬 실행
```bash
uvicorn services.message_service.apps.msg_service.main:app --reload --port 8080
python -m services.message_service.apps.push_worker.main
```
