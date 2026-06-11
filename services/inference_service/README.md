# inference-service

추론 결과 기반 사용자 상태 업데이트를 처리하는 FastAPI 서비스 및 스케줄 작업입니다.

## 일일 상태 동기화
`POST /jobs/daily-status-sync`

- `s3://<your-s3-bucket>/<prefix>/dt=YYYY-MM-DD/state_out.csv`를 읽습니다.
- 필수 CSV 컬럼: `uuid`, `date`, `cat_state`.
- `user_status.current_daily_status`를 업데이트합니다.
- 설정된 GSI를 통해 `user_friends.daily_status`를 팬아웃 업데이트합니다.
- 클라이언트가 상태를 새로고침할 수 있도록 활성 `STATE_REFRESH` Outbox 이벤트를 큐에 넣습니다.

스케줄러는 `DAILY_STATUS_SYNC_TIMEZONE` 기준으로 매일 `DAILY_STATUS_SYNC_HOUR`에 실행되며 전날 폴더를 로드합니다.

## 긴급 이벤트 흐름
`POST /events/critical`

```text
긴급 이벤트 API
-> 긴급 스냅샷 저장
-> SQS 큐 적재
-> Emergency Agent가 SQS 소비
-> Agent가 알림 대상 선택
-> Agent가 OutboxEvents에 CRITICAL_ALERT 이벤트 기록
-> Push Worker 폴링
-> FCM 알림 전달
```

현재 inference service 코드는 사용자를 긴급 상태로 표시하고, 긴급 스냅샷을 기록하며, Emergency Agent를 위해 SQS에 큐 적재하고, 친구 일일 상태 팬아웃을 업데이트합니다. `CRITICAL_ALERT` Outbox 이벤트를 직접 기록하지는 않습니다.

## 로컬 설정
1. `.env.example`을 `.env`로 복사합니다.
2. 의존성을 설치합니다.
   ```bash
   pip install -r services/inference_service/requirements.txt
   ```
3. DynamoDB 연결을 확인합니다.
   ```bash
   python services/inference_service/scripts/check_ddb_connection.py
   ```
4. API를 실행합니다.
   ```bash
   uvicorn services.inference_service.app.main:app --reload --port 8003
   ```

## 환경 변수
- `AWS_REGION`
- `DDB_USER_STATUS_TABLE`
- `DDB_FRIENDS_TABLE`
- `DDB_CRITICAL_CONTACTS_TABLE`
- `DDB_OUTBOX_TABLE`
- `DDB_USER_FRIENDS_GSI` (기본값 `GSI1`)
- `CRITICAL_AGENT_QUEUE_URL` 또는 `CRITICAL_AGENT_QUEUE_NAME`
- `CRITICAL_CONTACTS_TTL_DAYS` (기본값 `7`)
- `DAILY_STATUS_SYNC_ENABLED` (기본값 `true`)
- `DAILY_STATUS_S3_BUCKET` (기본값 `<your-s3-bucket>`)
- `DAILY_STATUS_S3_PREFIX` (기본값 `ml/outputs`)
- `DAILY_STATUS_SYNC_TIMEZONE` (기본값 `Asia/Seoul`)
- `DAILY_STATUS_SYNC_HOUR` (기본값 `6`)

## 공개 매니페스트 참고 사항
`deploy/k8s`에는 공개 포트폴리오용 예시 매니페스트가 포함되어 있습니다. 배포 전에 플레이스홀더 AWS 계정 ID, IAM 역할 ARN, ECR 이미지 URL, S3 버킷 이름, SQS 값, 테이블 이름, 시크릿을 교체해야 합니다.
