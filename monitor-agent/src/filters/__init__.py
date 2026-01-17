"""Filters - 규칙 기반 필터링 모듈

3단계 파이프라인의 1단계:
- CPU > 80%, 메모리 > 90%, 에러 로그 존재 등 규칙 기반 필터링
- 이상 감지 시만 Claude API 호출 (비용 절감)
"""

from filters.rules import FilterResult, RuleBasedFilter

__all__ = ["RuleBasedFilter", "FilterResult"]
